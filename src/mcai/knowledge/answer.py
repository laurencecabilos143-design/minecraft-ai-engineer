"""Deterministic, extractive, cited research answers.

No model is required. Every technical bullet is taken from a retrieved passage and
carries a source number. The composer refuses to fill gaps with invented APIs.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Sequence

from .models import (
    Loader,
    SearchResult,
    SourceType,
    Verification,
    normalize_loader,
    normalize_version,
)

_TERM_RE = re.compile(r"[a-z0-9_]+")
_SENTENCE_RE = re.compile(r"(?<=[.!?])\s+")

_STOPWORDS = frozenset(
    {
        "a", "an", "and", "are", "as", "at", "be", "by", "can", "do", "does",
        "for", "from", "how", "i", "if", "in", "is", "it", "my", "of", "on",
        "or", "should", "that", "the", "then", "there", "these", "this", "to",
        "use", "what", "when", "where", "which", "with", "you", "your",
    }
)

_TITLE_IGNORED = frozenset(
    {"add", "create", "make", "use", "using", "get", "set", "work", "works",
     "need", "want", "should", "customize"}
)

_VERIFICATION_LABELS = {
    Verification.VERIFIED: "Verified documentation and source code",
    Verification.COMMUNITY: "Community references",
    Verification.UNVERIFIED: "Unverified tutorial material",
}

_VERIFICATION_ORDER = {
    Verification.VERIFIED: 0,
    Verification.COMMUNITY: 1,
    Verification.UNVERIFIED: 2,
}


def _stem(token: str) -> str:
    if token.endswith("ies") and len(token) > 4:
        return token[:-3] + "y"
    if token.endswith(("ches", "shes", "sses", "xes", "zes")):
        return token[:-2]
    if token.endswith("s") and len(token) > 3 and not token.endswith(("ss", "us", "is")):
        return token[:-1]
    return token


def _terms(text: str) -> set[str]:
    return {
        _stem(token)
        for token in _TERM_RE.findall((text or "").lower())
        if token not in _STOPWORDS and len(token) > 1
    }


def _sentences(text: str) -> list[str]:
    normalized = " ".join((text or "").split())
    if not normalized:
        return []
    parts = [part.strip() for part in _SENTENCE_RE.split(normalized) if part.strip()]
    return parts or [normalized]


_CODE_CHARS = frozenset("{}[]();=<>/*\"|")


def _prose_quality(sentence: str) -> float:
    words = _TERM_RE.findall(sentence.lower())
    if len(words) < 5:
        return 0.0
    code_ratio = sum(1 for char in sentence if char in _CODE_CHARS) / max(1, len(sentence))
    quality = 1.0
    if code_ratio > 0.10:
        quality = 0.15
    elif code_ratio > 0.05:
        quality = 0.5
    if sentence.count(":") >= 4:
        quality *= 0.5
    if sentence.count("(") + sentence.count(")") > 6:
        quality *= 0.5
    if any(
        marker in sentence
        for marker in (
            "));",
            "::",
            "//",
            "->",
            "Codec.",
            "Builder.",
            "@Override",
            "@ApiStatus",
            "public ",
            "private ",
            "static ",
        )
    ):
        quality *= 0.15
    lowered = sentence.lower()
    if any(
        marker in lowered
        for marker in (
            "recommended section",
            "section to read",
            "table of contents",
            "built with mkdocs",
        )
    ):
        quality *= 0.1
    if lowered.startswith(
        ("public ", "private ", "protected ", "static ", "final ", "@", "//", "/*", "*")
    ):
        quality *= 0.2
    if sentence.count("...") >= 2:
        quality *= 0.5
    return quality


def _clip(text: str, limit: int = 420) -> str:
    if len(text) <= limit:
        return text
    clipped = text[: limit - 3].rsplit(" ", 1)[0].rstrip()
    return (clipped or text[: limit - 3]).rstrip() + "..."


@dataclass(frozen=True)
class Citation:
    index: int
    title: str
    url: str
    publisher: str
    source_type: SourceType
    minecraft_version: str
    loader: Loader
    verification: Verification
    retrieved_at: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "index": self.index,
            "title": self.title,
            "url": self.url,
            "publisher": self.publisher,
            "source_type": self.source_type.value,
            "minecraft_version": self.minecraft_version,
            "loader": self.loader.value,
            "verification": self.verification.value,
            "retrieved_at": self.retrieved_at,
        }


@dataclass(frozen=True)
class ResearchAnswer:
    question: str
    minecraft_version: str
    loader: Loader
    mode: str
    answer: str
    citations: tuple[Citation, ...] = ()
    warnings: tuple[str, ...] = ()
    coverage: float = 0.0
    title_coverage: float = 0.0
    results: tuple[SearchResult, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "question": self.question,
            "minecraft_version": self.minecraft_version,
            "loader": self.loader.value,
            "mode": self.mode,
            "answer": self.answer,
            "coverage": self.coverage,
            "title_coverage": self.title_coverage,
            "warnings": list(self.warnings),
            "citations": [citation.to_dict() for citation in self.citations],
            "results": [result.to_dict() for result in self.results],
        }


class AnswerComposer:
    """Build a cited answer from retrieved passages without inventing content."""

    def compose(
        self,
        question: str,
        results: Sequence[SearchResult],
        *,
        minecraft_version: str,
        loader: Loader | str,
        mode: str = "fts",
        strict: bool = False,
        verified_only: bool = False,
        max_findings: int = 8,
        extra_warnings: Sequence[str] = (),
    ) -> ResearchAnswer:
        if not question or not question.strip():
            raise ValueError("question must be a non-empty string")
        if max_findings <= 0:
            raise ValueError("max_findings must be positive")

        requested_version = normalize_version(minecraft_version)
        requested_loader = normalize_loader(loader)
        warnings = list(extra_warnings)

        safe_results: list[SearchResult] = []
        seen_chunks: set[int] = set()
        for result in results:
            if result.chunk_id in seen_chunks:
                continue
            if (
                requested_loader is not Loader.GENERAL
                and result.loader not in {requested_loader, Loader.GENERAL}
            ):
                warnings.append(
                    f"Excluded a {result.loader.value} source because the requested "
                    f"loader is {requested_loader.value}."
                )
                continue
            if requested_version.exact != "general":
                result_version = normalize_version(result.minecraft_version)
                allowed = (
                    result_version.exact == requested_version.exact
                    or result_version.exact == "general"
                    or result_version.family == requested_version.family
                )
                if strict:
                    allowed = result_version.exact == requested_version.exact
                if not allowed:
                    warnings.append(
                        f"Excluded a Minecraft {result.minecraft_version} source "
                        f"because the requested version is {requested_version.exact}."
                    )
                    continue
            if verified_only and result.verification is not Verification.VERIFIED:
                warnings.append(
                    f"Excluded a {result.verification.value} source because only "
                    "verified material was requested."
                )
                continue
            seen_chunks.add(result.chunk_id)
            safe_results.append(result)

        if not safe_results:
            answer = self._insufficient_answer(
                question, requested_version.exact, requested_loader, warnings
            )
            return ResearchAnswer(
                question=question,
                minecraft_version=requested_version.exact,
                loader=requested_loader,
                mode=mode,
                answer=answer,
                warnings=tuple(warnings),
            )

        self._add_conflict_warnings(safe_results, requested_loader, warnings)
        query_terms = _terms(question)
        coverage = self._coverage(query_terms, safe_results)
        title_coverage = self._title_coverage(query_terms, safe_results)
        if coverage < 0.5:
            warnings.append(
                "The retrieved passages cover only part of the question; treat the "
                "answer as partial and check the cited sources."
            )
        if title_coverage < 0.75:
            warnings.append(
                "No retrieved source title closely matches the question; the findings "
                "may describe related APIs rather than a complete answer."
            )

        findings = self._select_findings(
            query_terms, safe_results, max_findings=max_findings
        )
        citations: list[Citation] = []
        citation_index: dict[int, int] = {}
        grouped: dict[Verification, list[tuple[str, int]]] = {
            Verification.VERIFIED: [],
            Verification.COMMUNITY: [],
            Verification.UNVERIFIED: [],
        }

        for result, sentence in findings:
            index = citation_index.get(result.source_id)
            if index is None:
                index = len(citations) + 1
                citation_index[result.source_id] = index
                citations.append(
                    Citation(
                        index=index,
                        title=result.title,
                        url=result.url,
                        publisher=result.publisher,
                        source_type=result.source_type,
                        minecraft_version=result.minecraft_version,
                        loader=result.loader,
                        verification=result.verification,
                        retrieved_at=result.retrieved_at,
                    )
                )
            grouped[result.verification].append((sentence, index))

        answer = self._render_answer(
            question=question,
            requested_version=requested_version.exact,
            requested_loader=requested_loader,
            mode=mode,
            strict=strict,
            verified_only=verified_only,
            coverage=coverage,
            title_coverage=title_coverage,
            warnings=warnings,
            grouped=grouped,
            citations=citations,
            results=safe_results,
        )
        return ResearchAnswer(
            question=question,
            minecraft_version=requested_version.exact,
            loader=requested_loader,
            mode=mode,
            answer=answer,
            citations=tuple(citations),
            warnings=tuple(warnings),
            coverage=coverage,
            title_coverage=title_coverage,
            results=tuple(safe_results),
        )

    @staticmethod
    def _coverage(query_terms: set[str], results: Sequence[SearchResult]) -> float:
        if not query_terms:
            return 0.0
        available = _terms(" ".join(result.text for result in results))
        return len(query_terms & available) / len(query_terms)

    @staticmethod
    def _title_coverage(
        query_terms: set[str], results: Sequence[SearchResult]
    ) -> float:
        terms = query_terms - _TITLE_IGNORED
        if not terms:
            return 1.0
        return max(
            (
                len(terms & _terms(result.title)) / len(terms)
                for result in results
            ),
            default=0.0,
        )

    @staticmethod
    def _add_conflict_warnings(
        results: Sequence[SearchResult],
        requested_loader: Loader,
        warnings: list[str],
    ) -> None:
        mod_loaders = {
            result.loader
            for result in results
            if result.loader
            not in {Loader.GENERAL, Loader.JAVA, Loader.GRADLE, Loader.VANILLA}
        }
        if len(mod_loaders) > 1:
            names = ", ".join(sorted(loader.value for loader in mod_loaders))
            warnings.append(
                f"Retrieved material spans multiple mod loaders ({names}). Do not "
                "combine Forge and NeoForge instructions."
            )
        families = {
            normalize_version(result.minecraft_version).family
            for result in results
            if result.minecraft_version != "general"
        }
        if len(families) > 1:
            names = ", ".join(sorted(families))
            warnings.append(
                f"Retrieved material spans multiple Minecraft version families "
                f"({names}); check each source version before using it."
            )
        if requested_loader is Loader.GENERAL and len(mod_loaders) > 1:
            warnings.append(
                "No loader was fixed for this answer. Re-run with --loader forge "
                "or --loader neoforge for loader-safe instructions."
            )
        verifications = {result.verification for result in results}
        if verifications == {Verification.UNVERIFIED}:
            warnings.append(
                "Only unverified tutorial material matched. Verify every claim "
                "against official documentation before changing code."
            )
        elif Verification.UNVERIFIED in verifications:
            warnings.append(
                "Some findings are from unverified tutorials and are labeled "
                "separately from verified documentation."
            )
        if Verification.COMMUNITY in verifications:
            warnings.append(
                "Community wiki material is included; prefer official sources for "
                "API signatures and behavior."
            )

    @staticmethod
    def _select_findings(
        query_terms: set[str],
        results: Sequence[SearchResult],
        *,
        max_findings: int,
    ) -> list[tuple[SearchResult, str]]:
        scored: list[tuple[float, int, int, SearchResult, str]] = []
        for result_index, result in enumerate(results):
            sentences = _sentences(result.text)
            local: list[tuple[float, int, str]] = []
            for position, sentence in enumerate(sentences):
                if len(sentence) < 12:
                    continue
                overlap = len(query_terms & _terms(sentence)) / max(1, len(query_terms))
                if overlap <= 0.0:
                    continue
                quality = _prose_quality(sentence)
                if quality < 0.4:
                    continue
                bonus = 0.05 if position < 2 else 0.0
                verification_bonus = {
                    Verification.VERIFIED: 0.35,
                    Verification.COMMUNITY: 0.15,
                    Verification.UNVERIFIED: 0.0,
                }[result.verification]
                local.append(
                    (overlap * quality + bonus + verification_bonus, position, sentence)
                )
            local.sort(key=lambda item: (-item[0], item[1]))
            for score, position, sentence in local[:2]:
                scored.append(
                    (
                        score,
                        _VERIFICATION_ORDER[result.verification],
                        result_index,
                        result,
                        sentence,
                    )
                )

        if not scored:
            for result_index, result in enumerate(results[:3]):
                for position, sentence in enumerate(_sentences(result.text)[:4]):
                    if len(sentence) >= 12 and _prose_quality(sentence) > 0.2:
                        scored.append(
                            (
                                0.0,
                                _VERIFICATION_ORDER[result.verification],
                                result_index,
                                result,
                                sentence,
                            )
                        )

        scored.sort(key=lambda item: (-item[0], item[1], item[2]))
        selected: list[tuple[SearchResult, str]] = []
        seen: set[str] = set()
        counts = {
            Verification.VERIFIED: 0,
            Verification.COMMUNITY: 0,
            Verification.UNVERIFIED: 0,
        }
        limits = {
            Verification.VERIFIED: max_findings,
            Verification.COMMUNITY: 2,
            Verification.UNVERIFIED: 2,
        }
        for _score, _verification_order, _result_index, result, sentence in scored:
            verification = result.verification
            if counts[verification] >= limits[verification]:
                continue
            key = re.sub(r"\W+", " ", sentence.lower()).strip()
            if not key or key in seen:
                continue
            seen.add(key)
            counts[verification] += 1
            selected.append((result, _clip(sentence)))
            if len(selected) >= max_findings:
                break
        return selected

    @staticmethod
    def _render_answer(
        *,
        question: str,
        requested_version: str,
        requested_loader: Loader,
        mode: str,
        strict: bool,
        verified_only: bool,
        coverage: float,
        title_coverage: float,
        warnings: Sequence[str],
        grouped: dict[Verification, list[tuple[str, int]]],
        citations: Sequence[Citation],
        results: Sequence[SearchResult],
    ) -> str:
        lines = [
            f"# Research: {question}",
            "",
            f"Scope: Minecraft {requested_version} | loader {requested_loader.value} | "
            f"retrieval: {mode}",
            (
                "Filters: exact only"
                if strict
                else "Filters: exact + same-family + general"
            )
            + (" | verified only" if verified_only else ""),
            "",
            "## Key findings",
            "",
        ]
        for verification in (
            Verification.VERIFIED,
            Verification.COMMUNITY,
            Verification.UNVERIFIED,
        ):
            items = grouped.get(verification) or []
            if not items:
                continue
            lines.append(f"### {_VERIFICATION_LABELS[verification]}")
            for sentence, index in items:
                lines.append(f"- {sentence} [{index}]")
            lines.append("")

        if not any(grouped.values()):
            lines.append(
                "No extractable technical passages matched the question. The stored "
                "knowledge is insufficient for a safe answer."
            )
            lines.append("")

        lines.extend(["## Version and loader notes", ""])
        lines.append(
            f"- Requested: Minecraft {requested_version}, loader "
            f"{requested_loader.value}."
        )
        versions = sorted({result.minecraft_version for result in results})
        loaders = sorted({result.loader.value for result in results})
        lines.append(f"- Retrieved source versions: {', '.join(versions)}.")
        lines.append(f"- Retrieved source loaders: {', '.join(loaders)}.")
        lines.append(f"- Question-term coverage in retrieved passages: {coverage:.0%}.")
        lines.append(f"- Best source-title term coverage: {title_coverage:.0%}.")
        if warnings:
            for warning in warnings:
                lines.append(f"- {warning}")
        else:
            lines.append("- No version or loader conflict detected in the retrieved set.")
        lines.append("")

        lines.extend(["## Sources", ""])
        for citation in citations:
            lines.append(f"[{citation.index}] {citation.title}")
            lines.append(f"    {citation.url}")
            lines.append(
                f"    Minecraft {citation.minecraft_version} | "
                f"{citation.loader.value} | {citation.verification.value} | "
                f"retrieved {citation.retrieved_at}"
            )
        if not citations:
            lines.append("No sources were cited.")
        lines.extend(
            [
                "",
                "## Knowledge gaps",
                "",
                (
                    "- This is an extractive answer. Read the cited sources before "
                    "editing code or changing a build."
                ),
                (
                    "- The system does not execute retrieved content and does not "
                    "invent APIs or citations."
                ),
            ]
        )
        return "\n".join(lines).rstrip() + "\n"

    @staticmethod
    def _insufficient_answer(
        question: str,
        version: str,
        loader: Loader,
        warnings: Sequence[str],
    ) -> str:
        lines = [
            f"# Research: {question}",
            "",
            "I do not have enough stored, version/loader-safe knowledge to answer "
            "this safely.",
            "",
            f"Scope: Minecraft {version} | loader {loader.value}.",
            "",
            "This is a knowledge gap, not evidence that the API does not exist.",
            "",
            "## Next steps",
            "",
            "- Run `mcai knowledge bootstrap` to load the curated real-source catalog.",
            "- Add a relevant page with `mcai knowledge add-web ...` or a repository "
            "with `mcai knowledge add-github ...`.",
            "- Retry without `--strict` to include same-family versions, or ask a "
            "narrower question.",
        ]
        if warnings:
            lines.extend(["", "## Why this answer is limited", ""])
            lines.extend(f"- {warning}" for warning in warnings)
        return "\n".join(lines).rstrip() + "\n"
