"""CLI commands for the Minecraft knowledge and research system."""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
from dataclasses import replace
from pathlib import Path

from mcai.config import Settings
from mcai.errors import EmbeddingError, KnowledgeError, LLMError
from mcai.llm import create_llm_provider
from mcai.logging import get_logger

from .catalog import filter_catalog
from .embeddings import create_embedding_provider
from .connectors import (
    FileCache,
    FileConnector,
    GitHubClient,
    GitHubConnector,
    WebConnector,
    YouTubeTranscriptConnector,
)
from .models import Loader, SourceSpec, SourceType, Verification
from .research import BootstrapReport, ResearchService
from .store import KnowledgeStore

_WEB_SOURCE_TYPES = (
    SourceType.OFFICIAL_DOCS.value,
    SourceType.WIKI.value,
    SourceType.JAVA_DOCS.value,
    SourceType.GRADLE_DOCS.value,
)


def register_knowledge_subparser(subparsers: argparse._SubParsersAction) -> None:
    parser = subparsers.add_parser(
        "knowledge",
        help="research and query the Minecraft knowledge base",
    )
    parser.add_argument(
        "--db",
        type=Path,
        default=None,
        help="knowledge database path (default: knowledge.database_path)",
    )
    sub = parser.add_subparsers(dest="knowledge_command", required=True)

    sub.add_parser("init", help="create or verify the knowledge database")

    add_web = sub.add_parser("add-web", help="fetch and index a documentation page")
    add_web.add_argument("url")
    add_web.add_argument("--title", default="")
    add_web.add_argument("--publisher", default="")
    add_web.add_argument("--version", default="general")
    add_web.add_argument("--loader", choices=[item.value for item in Loader], default="general")
    add_web.add_argument(
        "--verification",
        choices=[item.value for item in Verification],
        default="community",
    )
    add_web.add_argument("--source-type", choices=_WEB_SOURCE_TYPES, default="official_docs")
    add_web.add_argument("--refresh", action="store_true")

    add_github = sub.add_parser("add-github", help="index source files from a GitHub repository")
    add_github.add_argument("repo", help="owner/repo or a github.com URL")
    add_github.add_argument("--title", default="")
    add_github.add_argument("--publisher", default="")
    add_github.add_argument("--version", default="general")
    add_github.add_argument("--loader", choices=[item.value for item in Loader], default="general")
    add_github.add_argument(
        "--verification",
        choices=[item.value for item in Verification],
        default="community",
    )
    add_github.add_argument("--ref", default=None, help="branch, tag, or commit")
    add_github.add_argument(
        "--path",
        action="append",
        default=[],
        help="only include paths with this prefix (repeatable)",
    )
    add_github.add_argument(
        "--extension",
        action="append",
        default=[],
        help="only include this extension, e.g. .java (repeatable)",
    )
    add_github.add_argument("--max-files", type=int, default=None)
    add_github.add_argument("--refresh", action="store_true")

    add_youtube = sub.add_parser(
        "add-youtube", help="index a YouTube tutorial transcript"
    )
    add_youtube.add_argument("url")
    add_youtube.add_argument("--transcript-file", type=Path, default=None)
    add_youtube.add_argument("--title", default="")
    add_youtube.add_argument("--channel", default="")
    add_youtube.add_argument("--version", default="general")
    add_youtube.add_argument("--loader", choices=[item.value for item in Loader], default="general")
    add_youtube.add_argument(
        "--verification",
        choices=[item.value for item in Verification],
        default="unverified",
    )

    add_file = sub.add_parser("add-file", help="index a local markdown/text/HTML file")
    add_file.add_argument("path", type=Path)
    add_file.add_argument("--url", default=None)
    add_file.add_argument("--title", default="")
    add_file.add_argument("--publisher", default="")
    add_file.add_argument(
        "--source-type",
        choices=[item.value for item in SourceType],
        default="file",
    )
    add_file.add_argument("--version", default="general")
    add_file.add_argument("--loader", choices=[item.value for item in Loader], default="general")
    add_file.add_argument(
        "--verification",
        choices=[item.value for item in Verification],
        default="community",
    )

    bootstrap = sub.add_parser(
        "bootstrap", help="fetch the curated real-source catalog"
    )
    bootstrap.add_argument("--refresh", action="store_true")
    bootstrap.add_argument("--only", default=None, help="filter by URL or title substring")
    bootstrap.add_argument("--no-embed", action="store_true", help="skip embedding generation")
    bootstrap.add_argument("--json", action="store_true")

    search = sub.add_parser("search", help="search indexed knowledge with citations")
    search.add_argument("query", nargs="+")
    search.add_argument("--version", default=None)
    search.add_argument("--loader", choices=[item.value for item in Loader], default=None)
    search.add_argument("--source-type", choices=[item.value for item in SourceType], default=None)
    search.add_argument(
        "--verification",
        choices=[item.value for item in Verification],
        default=None,
    )
    search.add_argument("--limit", type=int, default=10)
    search.add_argument("--strict", action="store_true")
    search.add_argument("--hybrid", action="store_true", help="combine FTS with embeddings when available")
    search.add_argument("--json", action="store_true")

    stats = sub.add_parser("stats", help="show knowledge base counts")
    stats.add_argument("--json", action="store_true")

    sources = sub.add_parser("sources", help="list indexed sources")
    sources.add_argument("--limit", type=int, default=50)
    sources.add_argument("--version", default=None)
    sources.add_argument("--loader", choices=[item.value for item in Loader], default=None)
    sources.add_argument("--json", action="store_true")

    embed = sub.add_parser("embed", help="build or refresh chunk embeddings")
    embed.add_argument("--refresh", action="store_true")
    embed.add_argument("--limit", type=int, default=None)
    embed.add_argument("--json", action="store_true")


def register_research_subparser(subparsers: argparse._SubParsersAction) -> None:
    parser = subparsers.add_parser(
        "research",
        help="answer a Minecraft development question with cited sources",
    )
    parser.add_argument("question", nargs="+")
    parser.add_argument("--minecraft-version", required=True, dest="minecraft_version")
    parser.add_argument("--loader", required=True, choices=[item.value for item in Loader])
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--strict", action="store_true")
    parser.add_argument("--verified-only", action="store_true")
    parser.add_argument("--fts-only", action="store_true")
    parser.add_argument("--db", type=Path, default=None)
    parser.add_argument("--json", action="store_true")


def register_ask_subparser(subparsers: argparse._SubParsersAction) -> None:
    parser = subparsers.add_parser(
        "ask",
        help="ask a Minecraft development question with grounded LLM or extractive answers",
    )
    parser.add_argument("question", nargs="+")
    parser.add_argument("--minecraft-version", required=True, dest="minecraft_version")
    parser.add_argument("--loader", required=True, choices=[item.value for item in Loader])
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--strict", action="store_true")
    parser.add_argument("--verified-only", action="store_true")
    parser.add_argument("--fts-only", action="store_true")
    parser.add_argument(
        "--extractive",
        action="store_true",
        help="skip the LLM and return the deterministic extractive answer",
    )
    parser.add_argument("--db", type=Path, default=None)
    parser.add_argument("--json", action="store_true")


def handle_ask(args: argparse.Namespace, settings: Settings) -> int:
    db_path = args.db or settings.knowledge.database_path
    try:
        store = KnowledgeStore(db_path)
    except Exception as exc:
        print(f"error: cannot open knowledge database {db_path}: {exc}", file=sys.stderr)
        return 2
    try:
        service = build_research_service(store, settings)
        answer = service.ask(
            " ".join(args.question),
            minecraft_version=args.minecraft_version,
            loader=args.loader,
            limit=args.limit,
            strict=args.strict,
            verified_only=args.verified_only,
            hybrid=not args.fts_only,
            use_llm=not args.extractive,
        )
        if args.json:
            print(json.dumps(answer.to_dict(), indent=2, sort_keys=True))
        else:
            sys.stdout.write(answer.answer)
        return 0
    except (KnowledgeError, ValueError, OSError, sqlite3.Error) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    finally:
        store.close()


def handle_research(args: argparse.Namespace, settings: Settings) -> int:
    db_path = args.db or settings.knowledge.database_path
    try:
        store = KnowledgeStore(db_path)
    except Exception as exc:
        print(f"error: cannot open knowledge database {db_path}: {exc}", file=sys.stderr)
        return 2
    try:
        service = build_research_service(store, settings)
        answer = service.research(
            " ".join(args.question),
            minecraft_version=args.minecraft_version,
            loader=args.loader,
            limit=args.limit,
            strict=args.strict,
            verified_only=args.verified_only,
            hybrid=not args.fts_only,
        )
        if args.json:
            print(json.dumps(answer.to_dict(), indent=2, sort_keys=True))
        else:
            sys.stdout.write(answer.answer)
        return 0
    except (KnowledgeError, ValueError, OSError, sqlite3.Error) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    finally:
        store.close()


def handle_knowledge(args: argparse.Namespace, settings: Settings) -> int:
    db_path = args.db or settings.knowledge.database_path
    try:
        store = KnowledgeStore(db_path)
    except Exception as exc:
        print(f"error: cannot open knowledge database {db_path}: {exc}", file=sys.stderr)
        return 2
    try:
        service = build_research_service(store, settings)
        command = args.knowledge_command
        if command == "init":
            print(
                f"knowledge database ready: {db_path} "
                f"(schema {store.schema_version})"
            )
            return 0
        if command == "add-web":
            return _add_web(args, service)
        if command == "add-github":
            return _add_github(args, service)
        if command == "add-youtube":
            return _add_youtube(args, service)
        if command == "add-file":
            return _add_file(args, service)
        if command == "bootstrap":
            return _bootstrap(args, service)
        if command == "search":
            return _search(args, service)
        if command == "stats":
            return _stats(args, service)
        if command == "sources":
            return _sources(args, service)
        if command == "embed":
            return _embed(args, service)
        raise KnowledgeError(f"unknown knowledge command: {command}")
    except (KnowledgeError, ValueError, OSError, sqlite3.Error) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    finally:
        store.close()


def build_research_service(store: KnowledgeStore, settings: Settings) -> ResearchService:
    knowledge = settings.knowledge
    web = WebConnector(
        allowed_domains=knowledge.allowed_domains,
        user_agent=knowledge.user_agent,
        timeout_seconds=knowledge.request_timeout_seconds,
        max_bytes=knowledge.max_download_bytes,
        delay_seconds=knowledge.request_delay_seconds,
        cache=FileCache(knowledge.cache_dir, knowledge.cache_ttl_seconds),
    )
    github = GitHubConnector(
        GitHubClient(
            token=os.environ.get("GITHUB_TOKEN"),
            timeout_seconds=knowledge.request_timeout_seconds,
            user_agent=knowledge.user_agent,
            max_bytes=knowledge.max_download_bytes,
        ),
        max_files=knowledge.max_github_files,
        delay_seconds=knowledge.request_delay_seconds,
    )
    youtube = YouTubeTranscriptConnector()
    file = FileConnector(max_bytes=knowledge.max_download_bytes)
    embedding_provider = create_embedding_provider(settings.embeddings)
    llm_provider = None
    llm_error = None
    try:
        llm_provider = create_llm_provider(settings.llm)
    except LLMError as exc:
        llm_error = str(exc)
    connectors = {
        SourceType.OFFICIAL_DOCS: web,
        SourceType.WIKI: web,
        SourceType.JAVA_DOCS: web,
        SourceType.GRADLE_DOCS: web,
        SourceType.GITHUB: github,
        SourceType.YOUTUBE: youtube,
        SourceType.FILE: file,
    }
    return ResearchService(
        store,
        connectors,
        chunk_size=knowledge.chunk_size,
        chunk_overlap=knowledge.chunk_overlap,
        embedding_provider=embedding_provider,
        embedding_batch_size=settings.embeddings.batch_size,
        vector_weight=settings.embeddings.hybrid_weight,
        candidate_limit=settings.embeddings.candidate_limit,
        llm_provider=llm_provider,
        llm_error=llm_error,
        llm_max_sources=settings.llm.max_sources,
        llm_max_source_chars=settings.llm.max_source_chars,
        llm_max_tokens=settings.llm.max_tokens,
        llm_temperature=settings.llm.temperature,
        logger=get_logger("knowledge"),
    )


def _report_ingest(report) -> int:
    if report.ok:
        chunks = sum(result.chunks for result in report.results)
        print(
            f"indexed {len(report.results)} document(s), {chunks} chunk(s): "
            f"{report.spec.title or report.spec.url}"
        )
        return 0
    print(f"error: {report.error}", file=sys.stderr)
    return 2


def _add_web(args, service: ResearchService) -> int:
    spec = SourceSpec(
        url=args.url,
        source_type=args.source_type,
        title=args.title,
        publisher=args.publisher,
        minecraft_version=args.version,
        loader=args.loader,
        verification=args.verification,
        metadata={"refresh": True} if args.refresh else {},
    )
    return _report_ingest(service.ingest(spec))


def _add_github(args, service: ResearchService) -> int:
    repo = args.repo.strip()
    is_url = repo.startswith(("http://", "https://"))
    metadata: dict = {}
    if not is_url:
        metadata["repo"] = repo
    if args.ref:
        metadata["ref"] = args.ref
    if args.path:
        metadata["paths"] = list(args.path)
    if args.extension:
        metadata["extensions"] = list(args.extension)
    if args.max_files is not None:
        metadata["max_files"] = args.max_files
    if args.refresh:
        metadata["refresh"] = True
    spec = SourceSpec(
        url=repo if is_url else f"https://github.com/{repo}",
        source_type=SourceType.GITHUB,
        title=args.title or f"{repo} source",
        publisher=args.publisher,
        minecraft_version=args.version,
        loader=args.loader,
        verification=args.verification,
        metadata=metadata,
    )
    return _report_ingest(service.ingest(spec))


def _add_youtube(args, service: ResearchService) -> int:
    metadata = {
        "channel": args.channel,
        "video_title": args.title or args.url,
    }
    if args.transcript_file is not None:
        metadata["transcript_path"] = str(args.transcript_file.expanduser())
    spec = SourceSpec(
        url=args.url,
        source_type=SourceType.YOUTUBE,
        title=args.title,
        publisher=args.channel,
        minecraft_version=args.version,
        loader=args.loader,
        verification=args.verification,
        metadata=metadata,
    )
    return _report_ingest(service.ingest(spec))


def _add_file(args, service: ResearchService) -> int:
    path = args.path.expanduser()
    url = args.url or path.resolve().as_uri()
    spec = SourceSpec(
        url=url,
        source_type=args.source_type,
        title=args.title,
        publisher=args.publisher,
        minecraft_version=args.version,
        loader=args.loader,
        verification=args.verification,
        metadata={"path": str(path)},
    )
    return _report_ingest(service.ingest(spec))


def _bootstrap(args, service: ResearchService) -> int:
    specs = filter_catalog(args.only)
    if not specs:
        raise KnowledgeError(f"no catalog sources matched {args.only!r}")
    reports = []
    for spec in specs:
        if args.refresh:
            spec = replace(spec, metadata={**spec.metadata, "refresh": True})
        report = service.ingest(spec)
        reports.append(report)
        if report.ok:
            chunks = sum(result.chunks for result in report.results)
            print(
                f"[ok]   {spec.title or spec.url} -> "
                f"{len(report.results)} document(s), {chunks} chunk(s)",
                file=sys.stderr,
            )
        else:
            print(
                f"[fail] {spec.title or spec.url} -> {report.error}",
                file=sys.stderr,
            )
    result = BootstrapReport(tuple(reports))
    embedded = 0
    embedding_error = None
    if not args.no_embed and service.embedding_provider is not None:
        try:
            embedded = service.embed_missing()
            print(
                f"[embeddings] {embedded} new vector(s) with "
                f"{service.embedding_provider.name}:{service.embedding_provider.model}",
                file=sys.stderr,
            )
        except (KnowledgeError, EmbeddingError) as exc:
            embedding_error = str(exc)
            print(f"[embeddings] skipped: {embedding_error}", file=sys.stderr)
    if args.json:
        payload = result.to_dict()
        payload["embeddings_added"] = embedded
        payload["embedding_error"] = embedding_error
        print(json.dumps(payload, indent=2, sort_keys=True))
    else:
        print(
            f"bootstrap: {result.success_count} succeeded, "
            f"{result.failure_count} failed, "
            f"{result.document_count} document(s), {result.chunk_count} chunk(s), "
            f"{embedded} new embedding(s)"
        )
    return 0 if result.success_count else 1


def _embed(args, service: ResearchService) -> int:
    if service.embedding_provider is None:
        print(
            "error: embeddings are disabled; set embeddings.provider to local-hash or openai",
            file=sys.stderr,
        )
        return 2
    try:
        added = service.embed_missing(refresh=args.refresh, limit=args.limit)
    except (KnowledgeError, EmbeddingError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    info = service.embedding_info()
    if args.json:
        payload = {"added": added, **info}
        print(json.dumps(payload, indent=2, sort_keys=True))
    else:
        print(
            f"embedded {added} chunk(s) with {info['provider']}:{info['model']} "
            f"({info['vectors']} total vector(s))"
        )
    return 0


def _search(args, service: ResearchService) -> int:
    query = " ".join(args.query)
    results = service.search(
        query,
        version=args.version,
        loader=args.loader,
        source_type=args.source_type,
        verification=args.verification,
        limit=args.limit,
        strict_filters=args.strict,
        hybrid=args.hybrid,
    )
    if args.hybrid and not service.embedding_ready():
        print(
            "warning: hybrid requested but embeddings are not built; used FTS only",
            file=sys.stderr,
        )
    if args.json:
        print(json.dumps([result.to_dict() for result in results], indent=2, sort_keys=True))
        return 0
    if not results:
        print("no results")
        return 0
    for index, result in enumerate(results, start=1):
        print(f"{index}. [{result.score:.4f}] {result.title}")
        print(
            f"   version={result.minecraft_version} loader={result.loader.value} "
            f"verification={result.verification.value} type={result.source_type.value}"
        )
        print(f"   {result.url} (retrieved {result.retrieved_at})")
        print(f"   {_excerpt(result.text)}")
        print()
    return 0


def _stats(args, service: ResearchService) -> int:
    stats = service.stats()
    if args.json:
        print(json.dumps(stats, indent=2, sort_keys=True))
        return 0
    print(f"database: {stats['database_path']} (schema {stats['schema_version']})")
    print(
        f"sources: {stats['sources']}  documents: {stats['documents']}  "
        f"chunks: {stats['chunks']}  embeddings: {stats.get('embeddings', 0)}"
    )
    embedding_config = stats.get("embedding_config", {})
    if embedding_config:
        print(
            "embedding config: "
            f"provider={embedding_config.get('provider')} "
            f"model={embedding_config.get('model')} "
            f"ready={embedding_config.get('ready')} "
            f"vectors={embedding_config.get('vectors')}"
        )
    for key in ("by_source_type", "by_version", "by_loader", "by_verification"):
        values = stats[key]
        rendered = ", ".join(f"{name}={count}" for name, count in values.items())
        print(f"{key}: {rendered or 'none'}")
    return 0


def _sources(args, service: ResearchService) -> int:
    sources = service.sources(limit=args.limit, version=args.version, loader=args.loader)
    if args.json:
        print(json.dumps([source.to_dict() for source in sources], indent=2, sort_keys=True))
        return 0
    if not sources:
        print("no sources")
        return 0
    for source in sources:
        print(f"[{source.id}] {source.title}")
        print(
            f"   version={source.minecraft_version} loader={source.loader.value} "
            f"verification={source.verification.value} type={source.source_type.value} "
            f"chunks={source.chunk_count}"
        )
        print(f"   {source.url} (retrieved {source.retrieved_at})")
        print()
    return 0


def _excerpt(text: str, limit: int = 400) -> str:
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    return text[: limit - 3].rstrip() + "..."
