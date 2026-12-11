"""Query-aware relevance ranking for Minecraft technical passages."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Sequence

from .models import SearchResult, SourceType, Verification
from .query import QueryAnalysis
from .text import is_boilerplate, prose_quality, terms

_AUTHORITY = {
    (Verification.VERIFIED, SourceType.OFFICIAL_DOCS): 0.18,
    (Verification.VERIFIED, SourceType.GITHUB): 0.14,
    (Verification.VERIFIED, SourceType.JAVA_DOCS): 0.06,
    (Verification.VERIFIED, SourceType.GRADLE_DOCS): 0.06,
    (Verification.COMMUNITY, SourceType.WIKI): 0.02,
    (Verification.COMMUNITY, SourceType.OFFICIAL_DOCS): 0.04,
    (Verification.UNVERIFIED, SourceType.YOUTUBE): -0.14,
    (Verification.UNVERIFIED, SourceType.WIKI): -0.08,
}


@dataclass(frozen=True)
class RankingFeatures:
    term_overlap: float
    concept_overlap: float
    phrase_score: float
    answerability: float
    title_overlap: float
    intent_score: float
    intent_bonus: float
    authority: float
    boilerplate_penalty: float
    code_penalty: float
    bonus: float


def ranking_features(analysis: QueryAnalysis, result: SearchResult) -> RankingFeatures:
    text_terms = terms(result.text)
    title_terms = terms(result.title)

    term_overlap = (
        len(analysis.terms & text_terms) / len(analysis.terms)
        if analysis.terms
        else 0.0
    )
    concept_overlap = analysis.concept_coverage(result.text, result.title)
    phrase_score = (
        sum(
            1
            for phrase in analysis.phrases
            if phrase in f"{result.title} {result.text}".lower()
        )
        / len(analysis.phrases)
        if analysis.phrases
        else 0.0
    )
    answerability = analysis.answerability(result.text, result.title)
    title_overlap = (
        len(analysis.terms & title_terms) / len(analysis.terms)
        if analysis.terms
        else 0.0
    )
    intent_score = analysis.intent_score(result.text, result.title)
    intent_bonus = 0.45 * intent_score
    if analysis.intent_title_match(result.title):
        intent_bonus += 0.10
    authority = _AUTHORITY.get(
        (result.verification, result.source_type),
        0.0,
    )

    boilerplate_penalty = 0.0
    if is_boilerplate(result.text):
        boilerplate_penalty -= 0.45
    if result.text.lower().lstrip().startswith(
        ("skip to", "homepage", "forums", "version:", "navigation")
    ):
        boilerplate_penalty -= 0.20

    code_penalty = 0.0
    if result.source_type is SourceType.GITHUB and prose_quality(result.text) < 0.25:
        code_penalty = -0.10
    if result.text.lstrip().startswith(("---", "+++", "@@")):
        code_penalty -= 0.15

    bonus = (
        0.18 * term_overlap
        + 0.22 * concept_overlap
        + 0.10 * phrase_score
        + 0.18 * answerability
        + 0.04 * title_overlap
        + intent_bonus
        + authority
        + boilerplate_penalty
        + code_penalty
    )
    return RankingFeatures(
        term_overlap=term_overlap,
        concept_overlap=concept_overlap,
        phrase_score=phrase_score,
        answerability=answerability,
        title_overlap=title_overlap,
        intent_score=intent_score,
        intent_bonus=intent_bonus,
        authority=authority,
        boilerplate_penalty=boilerplate_penalty,
        code_penalty=code_penalty,
        bonus=bonus,
    )


def normalize_scores(results: Sequence[SearchResult]) -> list[SearchResult]:
    if not results:
        return []
    maximum = max((result.score for result in results), default=0.0)
    if maximum <= 0.0:
        return [replace(result, score=0.0) for result in results]
    return [replace(result, score=max(0.0, result.score) / maximum) for result in results]


def rank_results(
    analysis: QueryAnalysis,
    results: Sequence[SearchResult],
    *,
    limit: int,
) -> list[SearchResult]:
    scored: list[tuple[float, int, SearchResult]] = []
    for index, result in enumerate(results):
        features = ranking_features(analysis, result)
        scored.append((result.score + features.bonus, index, result))
    scored.sort(key=lambda item: (-item[0], item[1]))
    return [
        replace(result, score=score)
        for score, _index, result in scored[:limit]
    ]
