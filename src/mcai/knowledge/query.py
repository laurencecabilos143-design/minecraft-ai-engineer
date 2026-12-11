"""Minecraft-aware query analysis and concept expansion.

The analyzer keeps the user's words, adds a small controlled vocabulary for
Minecraft world-generation concepts, and records which concepts a useful answer
should contain. It does not invent API instructions; it only guides retrieval
and answer selection.
"""

from __future__ import annotations

from dataclasses import dataclass

from .text import TERM_RE, stem, terms

_CONCEPT_VOCAB: dict[str, tuple[str, ...]] = {
    "biome": (
        "biome", "biomes", "biomebuilder", "biome_definition",
        "worldgen/biome", "worldgen biome",
    ),
    "register": (
        "register", "registered", "registration", "deferredregister",
        "registry", "registries", "registrysetbuilder", "bootstrap",
    ),
    "climate": (
        "climate", "temperature", "downfall", "precipitation",
        "has_precipitation", "temperature_modifier",
    ),
    "effects": (
        "effects", "special_effects", "water_color", "foliage_color",
        "grass_color", "sky_color", "fog_color", "ambient_particles",
    ),
    "features": (
        "feature", "features", "configured_feature", "placed_feature",
        "generation", "placement",
    ),
    "configured_feature": (
        "configured_feature", "configured feature", "configuredfeature",
        "feature", "features", "codec",
    ),
    "placed_feature": (
        "placed_feature", "placed feature", "placedfeature", "placement",
        "biomefilter", "counton...", "features",
    ),
    "tree": (
        "tree", "trees", "treeconfiguration", "vegetation",
        "configured_feature", "placed_feature", "features",
    ),
    "biome_modifier": (
        "biome_modifier", "biome modifier", "biome modifiers",
        "biomemodifier", "add_features", "remove_features",
        "add_spawns", "remove_spawns", "modify_biomes",
    ),
    "datagen": (
        "datagen", "datapackbuiltinentriesprovider", "registrysetbuilder",
        "gatherdata",
    ),
    "json": (
        "json", "type", "biomes", "features", "placement",
        "temperature", "effects",
    ),
}

_ANSWER_SIGNALS: dict[str, tuple[str, ...]] = {
    "custom_biome": (
        "biomebuilder", "biome_definition", "worldgen/biome", "register",
        "registry", "climate", "effects", "special_effects", "features",
        "temperature", "temperature_modifier", "downfall", "precipitation",
        "has_precipitation", "water_color", "foliage_color", "grass_color",
        "sky_color", "fog_color", "ambient_particles", "deferredregister",
        "biome",
    ),
    "features": (
        "configured_feature", "placed_feature", "bootstrap", "registrysetbuilder",
        "placement", "feature", "codec", "datagen", "register",
    ),
    "tree": (
        "treeconfiguration", "tree", "configured_feature", "placed_feature",
        "biome_modifier", "features", "placement", "vegetation",
    ),
    "biome_modifier": (
        "biome_modifier", "add_features", "remove_features", "add_spawns",
        "remove_spawns", "modify_biomes", "json", "biomes", "features", "datagen",
    ),
    "biome": (
        "biome", "climate", "effects", "features", "temperature",
        "precipitation", "register",
    ),
    "general": (),
}

_INTENT_SIGNALS: dict[str, tuple[str, ...]] = {
    "custom_biome": (
        "biome_definition", "biomebuilder", "climate", "temperature",
        "downfall", "precipitation", "has_precipitation", "special_effects",
        "water_color", "foliage_color", "grass_color", "sky_color",
        "fog_color", "ambient_particles", "worldgen/biome", "data pack",
        "json", "namespace",
    ),
    "features": (
        "configured_feature", "placed_feature", "registrysetbuilder",
        "datagen", "bootstrap", "placement", "codec",
    ),
    "tree": (
        "tree", "treeconfiguration", "vegetation", "placed_feature",
        "biome_modifier", "configured_feature",
    ),
    "biome_modifier": (
        "biome_modifier", "modify_biomes", "add_features", "remove_features",
        "add_spawns", "remove_spawns", "json", "datagen",
    ),
    "biome": ("biome", "climate", "effects", "features"),
    "general": (),
}

_REQUIRED_CONCEPTS: dict[str, tuple[str, ...]] = {
    "custom_biome": ("biome", "register", "climate", "effects", "features"),
    "features": ("configured_feature", "placed_feature", "register", "datagen"),
    "tree": ("tree", "configured_feature", "placed_feature", "biome_modifier"),
    "biome_modifier": ("biome_modifier", "json", "features", "datagen"),
    "biome": ("biome", "climate", "effects", "features"),
    "general": (),
}

_PHRASES = (
    "custom biomes",
    "custom biome",
    "register a custom biome",
    "biome definition",
    "biome builder",
    "biome modifiers",
    "biome modifier",
    "configured features",
    "configured feature",
    "placed features",
    "placed feature",
    "custom trees",
    "custom tree",
    "climate settings",
    "biome effects",
    "worldgen/biome",
    "add features",
    "remove features",
)

_PROCEDURAL_WORDS = ("how", "create", "add", "register", "configure", "set up")


def _vocab_terms(values: tuple[str, ...]) -> frozenset[str]:
    tokens: set[str] = set()
    for value in values:
        tokens.update(
            stem(token)
            for token in TERM_RE.findall(value.lower())
            if len(token) > 1
        )
    return frozenset(tokens)


_CONCEPT_TERMS = {name: _vocab_terms(values) for name, values in _CONCEPT_VOCAB.items()}
_ANSWER_TERMS = {name: _vocab_terms(values) for name, values in _ANSWER_SIGNALS.items()}
_INTENT_TERMS = {name: _vocab_terms(values) for name, values in _INTENT_SIGNALS.items()}


@dataclass(frozen=True)
class QueryAnalysis:
    original: str
    terms: frozenset[str]
    expanded_terms: frozenset[str]
    phrases: tuple[str, ...]
    intent: str
    required_concepts: tuple[str, ...]
    answer_signals: frozenset[str]
    procedural: bool
    fts_terms: tuple[str, ...]
    embedding_text: str

    def concept_coverage(self, text: str, title: str = "") -> float:
        if not self.required_concepts:
            return 0.0
        available = terms(f"{title} {text}")
        found = sum(
            1
            for concept in self.required_concepts
            if _CONCEPT_TERMS[concept] & available
        )
        return found / len(self.required_concepts)

    def answerability(self, text: str, title: str = "") -> float:
        if not self.answer_signals:
            return 0.0
        available = terms(f"{title} {text}")
        return len(self.answer_signals & available) / len(self.answer_signals)

    def intent_score(self, text: str, title: str = "") -> float:
        signals = _INTENT_TERMS.get(self.intent, frozenset())
        if not signals:
            return 0.0
        available = terms(f"{title} {text}")
        return len(signals & available) / len(signals)

    def intent_title_match(self, title: str) -> bool:
        signals = _INTENT_TERMS.get(self.intent, frozenset())
        return bool(signals & terms(title))

    def missing_concepts(self, text: str, title: str = "") -> tuple[str, ...]:
        available = terms(f"{title} {text}")
        return tuple(
            concept
            for concept in self.required_concepts
            if not (_CONCEPT_TERMS[concept] & available)
        )


def _detect_intent(lowered: str) -> str:
    if "biome modifier" in lowered or "biomemodifier" in lowered:
        return "biome_modifier"
    if "configured feature" in lowered or "placed feature" in lowered:
        return "features"
    if "tree" in lowered or "vegetation" in lowered:
        return "tree"
    if "biome" in lowered and any(
        word in lowered for word in ("create", "add", "register", "custom", "make")
    ):
        return "custom_biome"
    if "biome" in lowered:
        return "biome"
    return "general"


def analyze_query(query: str) -> QueryAnalysis:
    original = " ".join((query or "").split())
    lowered = original.lower()
    query_terms = frozenset(terms(original))
    phrases = tuple(phrase for phrase in _PHRASES if phrase in lowered)
    intent = _detect_intent(lowered)
    required = _REQUIRED_CONCEPTS[intent]

    expanded: set[str] = set()
    for concept in required:
        expanded.update(_CONCEPT_TERMS[concept])
    for phrase in phrases:
        expanded.update(
            stem(token)
            for token in TERM_RE.findall(phrase)
            if len(token) > 1
        )
    expanded -= query_terms

    fts_terms: list[str] = []
    for token in (*query_terms, *sorted(expanded)):
        if token not in fts_terms:
            fts_terms.append(token)

    embedding_parts = [original, *phrases, *sorted(expanded)]
    return QueryAnalysis(
        original=original,
        terms=query_terms,
        expanded_terms=frozenset(expanded),
        phrases=phrases,
        intent=intent,
        required_concepts=required,
        answer_signals=_ANSWER_TERMS[intent],
        procedural=any(word in lowered for word in _PROCEDURAL_WORDS),
        fts_terms=tuple(fts_terms[:48]),
        embedding_text=" ".join(part for part in embedding_parts if part),
    )


def concept_terms(concept: str) -> frozenset[str]:
    return _CONCEPT_TERMS.get(concept, frozenset())


def answer_signal_terms(intent: str) -> frozenset[str]:
    return _ANSWER_TERMS.get(intent, frozenset())
