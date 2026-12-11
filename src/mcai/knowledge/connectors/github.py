"""Index Java/Gradle source files from GitHub repositories."""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from dataclasses import replace
from typing import Callable
from urllib.parse import quote, urlparse

from mcai.errors import ConnectorError
from mcai.knowledge.models import KnowledgeDocument, SourceSpec, utc_now

from .base import Connector
from .web import RateLimiter

DEFAULT_EXTENSIONS: tuple[str, ...] = (
    ".java",
    ".kt",
    ".gradle",
    ".md",
    ".toml",
    ".json",
    ".yml",
    ".yaml",
    ".properties",
)

Transport = Callable[[str, dict[str, str]], tuple[int, dict[str, str], bytes]]


class GitHubClient:
    """Minimal GitHub REST client; the token is read from the environment by callers."""

    def __init__(
        self,
        token: str | None = None,
        *,
        timeout_seconds: float = 30.0,
        transport: Transport | None = None,
        user_agent: str = "MinecraftAIEngineer/0.1 (+research)",
        max_bytes: int = 5_000_000,
    ) -> None:
        self._token = token or None
        self.timeout_seconds = timeout_seconds
        self.max_bytes = max_bytes
        self._transport = transport or self._default_transport
        self.user_agent = user_agent

    def _headers(self, accept: str) -> dict[str, str]:
        headers = {
            "User-Agent": self.user_agent,
            "Accept": accept,
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if self._token:
            headers["Authorization"] = f"Bearer {self._token}"
        return headers

    def _default_transport(
        self, url: str, headers: dict[str, str]
    ) -> tuple[int, dict[str, str], bytes]:
        request = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=self.timeout_seconds) as response:
                data = response.read(self.max_bytes + 1)
                if len(data) > self.max_bytes:
                    raise ConnectorError(
                        f"GitHub response exceeds max_bytes for {url}"
                    )
                return (
                    int(response.status),
                    {str(k).lower(): str(v) for k, v in response.headers.items()},
                    data,
                )
        except urllib.error.HTTPError as exc:
            return (
                int(exc.code),
                {str(k).lower(): str(v) for k, v in (exc.headers or {}).items()},
                exc.read(),
            )
        except urllib.error.URLError as exc:
            raise ConnectorError(f"GitHub network error for {url}: {exc.reason}") from exc
        except (TimeoutError, OSError) as exc:
            raise ConnectorError(f"GitHub network error for {url}: {exc}") from exc

    def get_json(self, url: str) -> dict:
        status, _, body = self._transport(
            url, self._headers("application/vnd.github+json")
        )
        if status >= 400:
            raise ConnectorError(f"GitHub API returned HTTP {status} for {url}")
        try:
            data = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, ValueError) as exc:
            raise ConnectorError(f"GitHub API returned invalid JSON for {url}") from exc
        if not isinstance(data, dict):
            raise ConnectorError(f"GitHub API returned unexpected JSON for {url}")
        return data

    def get_text(self, url: str) -> str:
        status, _, body = self._transport(
            url, self._headers("application/vnd.github.raw")
        )
        if status >= 400:
            raise ConnectorError(f"GitHub API returned HTTP {status} for {url}")
        return body.decode("utf-8", errors="replace")


class GitHubConnector(Connector):
    """Fetch a bounded set of text files from a repository tree."""

    def __init__(
        self,
        client: GitHubClient,
        *,
        max_files: int = 25,
        max_file_bytes: int = 200_000,
        delay_seconds: float = 0.0,
        clock=utc_now,
    ) -> None:
        if max_files <= 0:
            raise ConnectorError("max_files must be positive")
        if max_file_bytes <= 0:
            raise ConnectorError("max_file_bytes must be positive")
        self.client = client
        self.max_files = max_files
        self.max_file_bytes = max_file_bytes
        self._rate_limiter = RateLimiter(delay_seconds)
        self._clock = clock

    def fetch(self, spec: SourceSpec) -> list[KnowledgeDocument]:
        repo = _repo_from_spec(spec)
        ref = spec.metadata.get("ref")
        if ref is not None and not isinstance(ref, str):
            raise ConnectorError("GitHub metadata['ref'] must be a string")

        paths = _as_prefixes(spec.metadata.get("paths", ()))
        extensions = _as_extensions(
            spec.metadata.get("extensions", DEFAULT_EXTENSIONS)
        )
        max_files = _as_positive_int(
            spec.metadata.get("max_files", self.max_files), "max_files"
        )

        repo_info = self.client.get_json(f"https://api.github.com/repos/{repo}")
        if not ref:
            ref = str(repo_info.get("default_branch") or "main")

        tree_url = (
            f"https://api.github.com/repos/{repo}/git/trees/"
            f"{quote(ref, safe='')}?recursive=1"
        )
        tree = self.client.get_json(tree_url)
        items = tree.get("tree", [])
        if not isinstance(items, list):
            raise ConnectorError("GitHub tree response did not contain a file list")

        selected = []
        for item in items:
            if not isinstance(item, dict) or item.get("type") != "blob":
                continue
            path = str(item.get("path", ""))
            size = item.get("size", 0)
            if not path or not isinstance(size, int) or size > self.max_file_bytes:
                continue
            if paths and not any(path.startswith(prefix) for prefix in paths):
                continue
            if extensions and not path.lower().endswith(extensions):
                continue
            selected.append(item)
        selected.sort(key=lambda item: str(item.get("path", "")))
        selected = selected[:max_files]
        if not selected:
            raise ConnectorError(
                f"no matching text files found in {repo} at ref {ref!r}"
            )

        license_id = (repo_info.get("license") or {}).get("spdx_id")
        documents: list[KnowledgeDocument] = []
        for item in selected:
            path = str(item["path"])
            self._rate_limiter.wait("api.github.com")
            contents_url = (
                f"https://api.github.com/repos/{repo}/contents/"
                f"{quote(path, safe='/')}?ref={quote(ref, safe='')}"
            )
            text = self.client.get_text(contents_url)
            if not text.strip() or "\x00" in text:
                continue
            metadata = {
                **spec.metadata,
                "repo": repo,
                "ref": ref,
                "path": path,
                "sha": item.get("sha"),
                "size_bytes": item.get("size"),
                "license": license_id,
                "tree_truncated": bool(tree.get("truncated", False)),
            }
            blob_url = f"https://github.com/{repo}/blob/{ref}/{path}"
            doc_spec = replace(
                spec,
                url=blob_url,
                publisher=spec.publisher or repo.split("/")[0],
            )
            documents.append(
                KnowledgeDocument.from_spec(
                    doc_spec,
                    text,
                    title=f"{repo}: {path}",
                    metadata=metadata,
                    retrieved_at=self._clock(),
                )
            )

        if not documents:
            raise ConnectorError(f"no readable text files found in {repo}")
        return documents


def _repo_from_spec(spec: SourceSpec) -> str:
    repo = spec.metadata.get("repo")
    if repo is not None:
        if not isinstance(repo, str):
            raise ConnectorError("GitHub metadata['repo'] must be a string")
        candidate = repo.strip()
    else:
        parsed = urlparse(spec.url)
        host = (parsed.hostname or "").lower()
        if host not in {"github.com", "www.github.com"}:
            raise ConnectorError(
                "GitHub sources must use github.com or set metadata['repo']"
            )
        parts = [part for part in parsed.path.split("/") if part]
        if len(parts) < 2:
            raise ConnectorError(f"could not parse a repository from {spec.url!r}")
        candidate = f"{parts[0]}/{parts[1]}"

    if not _REPO_RE.match(candidate):
        raise ConnectorError(f"invalid GitHub repository name: {candidate!r}")
    return candidate


def _as_prefixes(value) -> tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, str):
        value = (value,)
    if not isinstance(value, (list, tuple)):
        raise ConnectorError("GitHub metadata['paths'] must be a list of strings")
    return tuple(str(part).strip() for part in value if str(part).strip())


def _as_extensions(value) -> tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, str):
        value = (value,)
    if not isinstance(value, (list, tuple)):
        raise ConnectorError(
            "GitHub metadata['extensions'] must be a list of strings"
        )
    extensions = []
    for extension in value:
        text = str(extension).strip().lower()
        if not text:
            continue
        if not text.startswith("."):
            text = "." + text
        extensions.append(text)
    return tuple(extensions)


def _as_positive_int(value, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ConnectorError(f"GitHub metadata['{name}'] must be a positive integer")
    return value


_REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
