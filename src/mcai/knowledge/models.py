"""Knowledge records and Minecraft version normalization."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any
from urllib.parse import urlparse

from mcai.errors import KnowledgeError


class SourceType(str, Enum):
    OFFICIAL_DOCS = "official_docs"
    WIKI = "wiki"
    GITHUB = "github"
    YOUTUBE = "youtube"
    FILE = "file"
    JAVA_DOCS = "java_docs"
    GRADLE_DOCS = "gradle_docs"


class Verification(str, Enum):
    VERIFIED = "verified"
    COMMUNITY = "community"
    UNVERIFIED = "unverified"


class Loader(str, Enum):
    VANILLA = "vanilla"
    FORGE = "forge"
    NEOFORGE = "neoforge"
    FABRIC = "fabric"
    JAVA = "java"
    GRADLE = "gradle"
    GENERAL = "general"


_VERSION_RE = re.compile(
    r"^(\d+)\.(\d+)(?:\.(\d+|x))?(?:[-+][A-Za-z0-9.\-]+)?$"
)

_LOADER_ALIASES = {
    "minecraft": Loader.VANILLA,
    "neo": Loader.NEOFORGE,
    "neo-forge": Loader.NEOFORGE,
    "neoforge": Loader.NEOFORGE,
    "minecraftforge": Loader.FORGE,
    "forge": Loader.FORGE,
    "fabric": Loader.FABRIC,
    "vanilla": Loader.VANILLA,
    "java": Loader.JAVA,
    "gradle": Loader.GRADLE,
    "general": Loader.GENERAL,
}

_SOURCE_TYPE_ALIASES = {
    "official": SourceType.OFFICIAL_DOCS,
    "docs": SourceType.OFFICIAL_DOCS,
    "official_docs": SourceType.OFFICIAL_DOCS,
    "wiki": SourceType.WIKI,
    "github": SourceType.GITHUB,
    "youtube": SourceType.YOUTUBE,
    "video": SourceType.YOUTUBE,
    "file": SourceType.FILE,
    "java": SourceType.JAVA_DOCS,
    "java_docs": SourceType.JAVA_DOCS,
    "gradle": SourceType.GRADLE_DOCS,
    "gradle_docs": SourceType.GRADLE_DOCS,
}

_VERIFICATION_ALIASES = {
    "verified": Verification.VERIFIED,
    "official": Verification.VERIFIED,
    "community": Verification.COMMUNITY,
    "unverified": Verification.UNVERIFIED,
    "tutorial": Verification.UNVERIFIED,
}


@dataclass(frozen=True)
class VersionInfo:
    exact: str
    family: str


def normalize_version(value: str) -> VersionInfo:
    """Return the exact version and its major.minor family."""
    if not isinstance(value, str):
        raise KnowledgeError("minecraft_version must be a string")
    text = value.strip().lower()
    if not text or text == "general":
        return VersionInfo(exact="general", family="general")
    match = _VERSION_RE.match(text)
    if not match:
        raise KnowledgeError(
            "minecraft_version must be 'general' or a version like 1.21.1, "
            f"1.21.x, or 1.20; got {value!r}"
        )
    return VersionInfo(exact=text, family=f"{match.group(1)}.{match.group(2)}")


def normalize_loader(value: Loader | str) -> Loader:
    if isinstance(value, Loader):
        return value
    if not isinstance(value, str):
        raise KnowledgeError("loader must be a string")
    key = value.strip().lower().replace(" ", "")
    loader = _LOADER_ALIASES.get(key)
    if loader is None:
        raise KnowledgeError(
            f"loader must be one of {sorted({item.value for item in Loader})}; got {value!r}"
        )
    return loader


def normalize_source_type(value: SourceType | str) -> SourceType:
    if isinstance(value, SourceType):
        return value
    if not isinstance(value, str):
        raise KnowledgeError("source_type must be a string")
    source_type = _SOURCE_TYPE_ALIASES.get(value.strip().lower())
    if source_type is None:
        raise KnowledgeError(
            f"source_type must be one of {sorted({item.value for item in SourceType})}; got {value!r}"
        )
    return source_type


def normalize_verification(value: Verification | str) -> Verification:
    if isinstance(value, Verification):
        return value
    if not isinstance(value, str):
        raise KnowledgeError("verification must be a string")
    verification = _VERIFICATION_ALIASES.get(value.strip().lower())
    if verification is None:
        raise KnowledgeError(
            f"verification must be one of {sorted({item.value for item in Verification})}; got {value!r}"
        )
    return verification


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def isoformat_z(moment: datetime) -> str:
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return (
        moment.astimezone(timezone.utc)
        .isoformat(timespec="seconds")
        .replace("+00:00", "Z")
    )


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _validate_datetime(value: datetime | None, name: str) -> datetime | None:
    if value is None:
        return None
    if not isinstance(value, datetime):
        raise KnowledgeError(f"{name} must be a datetime or None")
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


@dataclass(frozen=True)
class SourceSpec:
    """A request to ingest one source or a family of files."""

    url: str
    source_type: SourceType | str
    title: str = ""
    publisher: str = ""
    minecraft_version: str = "general"
    loader: Loader | str = Loader.GENERAL
    verification: Verification | str = Verification.COMMUNITY
    published_at: datetime | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    version_family: str = field(init=False, default="general", compare=False)

    def __post_init__(self) -> None:
        if not isinstance(self.url, str) or not self.url.strip():
            raise KnowledgeError("url must be a non-empty string")
        url = self.url.strip()
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https", "file"}:
            raise KnowledgeError(f"url must use http, https, or file: {url!r}")
        object.__setattr__(self, "url", url)
        if self.title is not None and not isinstance(self.title, str):
            raise KnowledgeError("title must be a string")
        object.__setattr__(self, "title", (self.title or "").strip())
        if self.publisher is not None and not isinstance(self.publisher, str):
            raise KnowledgeError("publisher must be a string")
        object.__setattr__(self, "publisher", (self.publisher or "").strip())
        version = normalize_version(self.minecraft_version)
        object.__setattr__(self, "minecraft_version", version.exact)
        object.__setattr__(self, "version_family", version.family)
        object.__setattr__(self, "source_type", normalize_source_type(self.source_type))
        object.__setattr__(self, "loader", normalize_loader(self.loader))
        object.__setattr__(
            self, "verification", normalize_verification(self.verification)
        )
        object.__setattr__(
            self,
            "published_at",
            _validate_datetime(self.published_at, "published_at"),
        )
        if not isinstance(self.metadata, dict):
            raise KnowledgeError("metadata must be a dictionary")
        object.__setattr__(self, "metadata", dict(self.metadata))


@dataclass(frozen=True)
class KnowledgeDocument:
    """A cleaned document ready for chunking and storage."""

    url: str
    title: str
    content: str
    source_type: SourceType | str
    publisher: str
    minecraft_version: str
    loader: Loader | str
    verification: Verification | str
    retrieved_at: datetime
    published_at: datetime | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    content_hash: str = ""
    version_family: str = field(init=False, default="general", compare=False)

    def __post_init__(self) -> None:
        content = (self.content or "").strip()
        if not content:
            raise KnowledgeError("document content must not be empty")
        object.__setattr__(self, "content", content)
        if not isinstance(self.url, str) or not self.url.strip():
            raise KnowledgeError("document url must be a non-empty string")
        if not isinstance(self.title, str) or not self.title.strip():
            raise KnowledgeError("document title must be a non-empty string")
        version = normalize_version(self.minecraft_version)
        object.__setattr__(self, "minecraft_version", version.exact)
        object.__setattr__(self, "version_family", version.family)
        object.__setattr__(self, "source_type", normalize_source_type(self.source_type))
        object.__setattr__(self, "loader", normalize_loader(self.loader))
        object.__setattr__(
            self, "verification", normalize_verification(self.verification)
        )
        retrieved_at = _validate_datetime(self.retrieved_at, "retrieved_at")
        if retrieved_at is None:
            raise KnowledgeError("retrieved_at is required")
        object.__setattr__(self, "retrieved_at", retrieved_at)
        object.__setattr__(
            self,
            "published_at",
            _validate_datetime(self.published_at, "published_at"),
        )
        if not isinstance(self.metadata, dict):
            raise KnowledgeError("metadata must be a dictionary")
        object.__setattr__(self, "metadata", dict(self.metadata))
        expected = content_hash(content)
        if self.content_hash and self.content_hash != expected:
            raise KnowledgeError("content_hash does not match content")
        object.__setattr__(self, "content_hash", expected)

    @classmethod
    def from_spec(
        cls,
        spec: SourceSpec,
        content: str,
        *,
        retrieved_at: datetime | None = None,
        title: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> "KnowledgeDocument":
        merged = dict(spec.metadata)
        if metadata:
            merged.update(metadata)
        return cls(
            url=spec.url,
            title=(title or spec.title or spec.url).strip(),
            content=content,
            source_type=spec.source_type,
            publisher=spec.publisher,
            minecraft_version=spec.minecraft_version,
            loader=spec.loader,
            verification=spec.verification,
            retrieved_at=retrieved_at or utc_now(),
            published_at=spec.published_at,
            metadata=merged,
        )


@dataclass(frozen=True)
class SearchResult:
    chunk_id: int
    source_id: int
    title: str
    url: str
    publisher: str
    source_type: SourceType
    minecraft_version: str
    loader: Loader
    verification: Verification
    retrieved_at: str
    text: str
    score: float
    retrieval: str = "fts"

    @property
    def citation(self) -> str:
        return f"{self.title} — {self.url} (retrieved {self.retrieved_at})"

    def to_dict(self) -> dict[str, Any]:
        return {
            "chunk_id": self.chunk_id,
            "source_id": self.source_id,
            "title": self.title,
            "url": self.url,
            "publisher": self.publisher,
            "source_type": self.source_type.value,
            "minecraft_version": self.minecraft_version,
            "loader": self.loader.value,
            "verification": self.verification.value,
            "retrieved_at": self.retrieved_at,
            "text": self.text,
            "score": self.score,
            "retrieval": self.retrieval,
            "citation": self.citation,
        }


@dataclass(frozen=True)
class SourceRecord:
    id: int
    url: str
    title: str
    source_type: SourceType
    publisher: str
    minecraft_version: str
    loader: Loader
    verification: Verification
    retrieved_at: str
    updated_at: str
    content_hash: str
    chunk_count: int = 0
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "url": self.url,
            "title": self.title,
            "source_type": self.source_type.value,
            "publisher": self.publisher,
            "minecraft_version": self.minecraft_version,
            "loader": self.loader.value,
            "verification": self.verification.value,
            "retrieved_at": self.retrieved_at,
            "updated_at": self.updated_at,
            "content_hash": self.content_hash,
            "chunk_count": self.chunk_count,
            "metadata": self.metadata,
        }


@dataclass(frozen=True)
class IngestResult:
    source_id: int
    url: str
    title: str
    status: str
    chunks: int
    content_chars: int
    retrieved_at: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_id": self.source_id,
            "url": self.url,
            "title": self.title,
            "status": self.status,
            "chunks": self.chunks,
            "content_chars": self.content_chars,
            "retrieved_at": self.retrieved_at,
        }
