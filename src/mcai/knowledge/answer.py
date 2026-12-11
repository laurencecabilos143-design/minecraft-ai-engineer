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
from .query import QueryAnalysis, analyze_query
from .ranking import ranking_features
from .text import clip, prose_quality, sentences, terms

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
    answerability: float = 0.0
    missing_concepts: tuple[str, ...] = ()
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
            "answerability": self.answerability,
            "missing_concepts": list(self.missing_concepts),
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
        max_findings: int = 10,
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
                and result.loader not in {requested_loader, Loader.GENERAL, Loader.VANILLA}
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
        analysis = analyze_query(question)
        coverage = self._coverage(analysis, safe_results)
        title_coverage = self._title_coverage(analysis.terms, safe_results)
        missing_concepts = analysis.missing_concepts(
            " ".join(result.text for result in safe_results),
            " ".join(result.title for result in safe_results),
        )
        if coverage < 0.5:
            warnings.append(
                "The retrieved passages cover only part of the question; treat the "
                "answer as partial and check the cited sources."
            )
        top_title_matches_intent = bool(safe_results) and analysis.intent_title_match(
            safe_results[0].title
        )
        if title_coverage < 0.75 and not top_title_matches_intent:
            warnings.append(
                "No retrieved source title closely matches the question; the findings "
                "may describe related APIs rather than a complete answer."
            )

        findings, answerability = self._select_findings(
            analysis, safe_results, max_findings=max_findings
        )
        if analysis.procedural and answerability < 0.4:
            warnings.append(
                "No retrieved passage contains a concrete procedure or API for this "
                "question; the answer may describe related concepts only."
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
            answerability=answerability,
            missing_concepts=missing_concepts,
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
            answerability=answerability,
            missing_concepts=missing_concepts,
            results=tuple(safe_results),
        )

    @staticmethod
    def _coverage(analysis: QueryAnalysis, results: Sequence[SearchResult]) -> float:
        if analysis.required_concepts:
            return analysis.concept_coverage(
                " ".join(result.text for result in results),
                " ".join(result.title for result in results),
            )
        if not analysis.terms:
            return 0.0
        available = terms(" ".join(result.text for result in results))
        return len(analysis.terms & available) / len(analysis.terms)

    @staticmethod
    def _title_coverage(
        query_terms: frozenset[str], results: Sequence[SearchResult]
    ) -> float:
        title_terms = set(query_terms) - _TITLE_IGNORED
        if not title_terms:
            return 1.0
        return max(
            (
                len(title_terms & terms(result.title)) / len(title_terms)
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
        analysis: QueryAnalysis,
        results: Sequence[SearchResult],
        *,
        max_findings: int,
    ) -> tuple[list[tuple[SearchResult, str]], float]:
        scored: list[tuple[float, int, int, SearchResult, str, float]] = []
        for result_index, result in enumerate(results):
            features = ranking_features(analysis, result)
            authority = features.authority
            intent_bonus = features.intent_bonus
            local: list[tuple[float, int, str, float]] = []
            for position, sentence in enumerate(sentences(result.text)):
                if len(sentence) < 12:
                    continue
                sentence_terms = terms(sentence)
                overlap = (
                    len(analysis.terms & sentence_terms) / len(analysis.terms)
                    if analysis.terms
                    else 0.0
                )
                concept = analysis.concept_coverage(sentence)
                phrase = (
                    sum(1 for item in analysis.phrases if item in sentence.lower())
                    / len(analysis.phrases)
                    if analysis.phrases
                    else 0.0
                )
                signal = analysis.answerability(sentence)
                if overlap <= 0.0 and concept <= 0.0 and phrase <= 0.0:
                    continue
                quality = prose_quality(sentence)
                code_like = any(
                    marker in sentence
                    for marker in (
                        "{", "}", ";", "//", "public ", "private ", "static ",
                        "ResourceKey", "Registry", "bootstrap", "codec()",
                    )
                )
                if quality < 0.35 and not (
                    (concept >= 0.4 and signal >= 0.10 and quality >= 0.25)
                    or (code_like and concept >= 0.75 and signal >= 0.25)
                ):
                    continue
                sentence_intent = analysis.intent_score(sentence, result.title)
                score = (
                    0.28 * overlap
                    + 0.30 * concept
                    + 0.10 * phrase
                    + 0.25 * signal
                    + 0.07 * quality
                    + 0.25 * sentence_intent
                    + authority
                    + intent_bonus
                )
                if position < 2:
                    score += 0.02
                if analysis.intent == "custom_biome" and any(
                    marker in sentence.lower()
                    for marker in ("worldgen/biome", "biome definition", "stored as json")
                ):
                    score += 0.18
                local.append((score, position, sentence, signal))
            local.sort(key=lambda item: (-item[0], item[1]))
            for score, _position, sentence, signal in local[:4]:
                scored.append(
                    (
                        score,
                        _VERIFICATION_ORDER[result.verification],
                        result_index,
                        result,
                        sentence,
                        signal,
                    )
                )

        scored.sort(key=lambda item: (-item[0], item[1], item[2]))
        selected: list[tuple[SearchResult, str]] = []
        seen: set[str] = set()
        max_signal = 0.0
        counts = {
            Verification.VERIFIED: 0,
            Verification.COMMUNITY: 0,
            Verification.UNVERIFIED: 0,
        }
        limits = {
            Verification.VERIFIED: max_findings,
            Verification.COMMUNITY: min(4, max_findings),
            Verification.UNVERIFIED: 2,
        }
        for _score, _verification_order, _result_index, result, sentence, signal in scored:
            verification = result.verification
            if counts[verification] >= limits[verification]:
                continue
            key = re.sub(r"\W+", " ", sentence.lower()).strip()
            if not key or key in seen:
                continue
            seen.add(key)
            counts[verification] += 1
            max_signal = max(max_signal, signal)
            selected.append((result, clip(sentence)))
            if len(selected) >= max_findings:
                break
        return selected, min(1.0, max_signal * 4.0)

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
        answerability: float,
        missing_concepts: Sequence[str],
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
        lines.append(f"- Required-concept coverage in retrieved passages: {coverage:.0%}.")
        lines.append(f"- Passage answerability: {answerability:.0%}.")
        lines.append(f"- Best source-title term coverage: {title_coverage:.0%}.")
        if missing_concepts:
            lines.append(
                "- Missing concepts: " + ", ".join(missing_concepts) + "."
            )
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
