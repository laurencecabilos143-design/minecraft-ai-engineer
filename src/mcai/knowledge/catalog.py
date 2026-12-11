"""Curated real sources for the Minecraft modding knowledge base.

Every URL here was checked against the live source. Version tags are explicit so
1.20.x Forge knowledge does not leak into 1.21.x NeoForge answers. YouTube
transcripts are excerpts retrieved from the public tutorial pages and are marked
``unverified`` because tutorials can lag behind or simplify the real API.
"""

from __future__ import annotations

from pathlib import Path

from .models import Loader, SourceSpec, SourceType, Verification

_REPO_ROOT = Path(__file__).resolve().parents[3]


def _transcript(name: str) -> str:
    candidates = (
        _REPO_ROOT / "knowledge" / "transcripts" / name,
        Path.cwd() / "knowledge" / "transcripts" / name,
    )
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    return str(candidates[0])


def _topics(*values: str) -> dict:
    return {"topics": list(values)}


CATALOG: tuple[SourceSpec, ...] = (
    # Minecraft Wiki: vanilla behavior, version-agnostic.
    SourceSpec(
        url="https://minecraft.wiki/w/Biome",
        source_type=SourceType.WIKI,
        title="Biome - Minecraft Wiki",
        publisher="Minecraft Wiki",
        minecraft_version="general",
        loader=Loader.VANILLA,
        verification=Verification.COMMUNITY,
        metadata=_topics("biome", "worldgen", "vanilla"),
    ),
    SourceSpec(
        url="https://minecraft.wiki/w/World_generation",
        source_type=SourceType.WIKI,
        title="World generation - Minecraft Wiki",
        publisher="Minecraft Wiki",
        minecraft_version="general",
        loader=Loader.VANILLA,
        verification=Verification.COMMUNITY,
        metadata=_topics("worldgen", "terrain", "vanilla"),
    ),
    SourceSpec(
        url="https://minecraft.wiki/w/Tree",
        source_type=SourceType.WIKI,
        title="Tree - Minecraft Wiki",
        publisher="Minecraft Wiki",
        minecraft_version="general",
        loader=Loader.VANILLA,
        verification=Verification.COMMUNITY,
        metadata=_topics("tree", "vegetation", "vanilla"),
    ),
    SourceSpec(
        url="https://minecraft.wiki/w/Biome_definition_(Java_Edition)",
        source_type=SourceType.WIKI,
        title="Biome definition (Java Edition) - Minecraft Wiki",
        publisher="Minecraft Wiki",
        minecraft_version="general",
        loader=Loader.VANILLA,
        verification=Verification.COMMUNITY,
        metadata=_topics(
            "biome", "biome_definition", "climate", "effects", "features",
            "json", "registration", "vanilla",
        ),
    ),
    SourceSpec(
        url="https://minecraft.wiki/w/Configured_feature",
        source_type=SourceType.WIKI,
        title="Configured feature - Minecraft Wiki",
        publisher="Minecraft Wiki",
        minecraft_version="general",
        loader=Loader.VANILLA,
        verification=Verification.COMMUNITY,
        metadata=_topics("configured_feature", "feature", "json", "vanilla"),
    ),
    SourceSpec(
        url="https://minecraft.wiki/w/Placed_feature",
        source_type=SourceType.WIKI,
        title="Placed feature - Minecraft Wiki",
        publisher="Minecraft Wiki",
        minecraft_version="general",
        loader=Loader.VANILLA,
        verification=Verification.COMMUNITY,
        metadata=_topics("placed_feature", "placement", "feature", "json", "vanilla"),
    ),
    # NeoForge 1.21.1 documentation.
    SourceSpec(
        url="https://docs.neoforged.net/docs/1.21.1/worldgen/biomemodifier",
        source_type=SourceType.OFFICIAL_DOCS,
        title="Biome Modifiers - NeoForge Docs",
        publisher="NeoForged",
        minecraft_version="1.21.1",
        loader=Loader.NEOFORGE,
        verification=Verification.VERIFIED,
        metadata=_topics("biome", "biome_modifier", "worldgen"),
    ),
    SourceSpec(
        url="https://docs.neoforged.net/docs/worldgen/chunkgeneration",
        source_type=SourceType.OFFICIAL_DOCS,
        title="Chunk Generation - NeoForge Docs",
        publisher="NeoForged",
        minecraft_version="1.21.x",
        loader=Loader.NEOFORGE,
        verification=Verification.VERIFIED,
        metadata=_topics("worldgen", "chunk", "terrain"),
    ),
    SourceSpec(
        url="https://docs.neoforged.net/docs/1.21.1/resources",
        source_type=SourceType.OFFICIAL_DOCS,
        title="Resources - NeoForge Docs",
        publisher="NeoForged",
        minecraft_version="1.21.1",
        loader=Loader.NEOFORGE,
        verification=Verification.VERIFIED,
        metadata=_topics("datapack", "resources", "worldgen"),
    ),
    SourceSpec(
        url="https://docs.neoforged.net/docs/1.21.1/concepts/registries",
        source_type=SourceType.OFFICIAL_DOCS,
        title="Registries - NeoForge Docs",
        publisher="NeoForged",
        minecraft_version="1.21.1",
        loader=Loader.NEOFORGE,
        verification=Verification.VERIFIED,
        metadata=_topics("registry", "worldgen"),
    ),
    # Forge 1.20.x / 1.21.x documentation.
    SourceSpec(
        url="https://docs.minecraftforge.net/en/1.20.x/",
        source_type=SourceType.OFFICIAL_DOCS,
        title="Forge Documentation 1.20.x",
        publisher="MinecraftForge",
        minecraft_version="1.20.x",
        loader=Loader.FORGE,
        verification=Verification.VERIFIED,
        metadata=_topics("forge", "modding"),
    ),
    SourceSpec(
        url="https://docs.minecraftforge.net/en/latest/concepts/registries",
        source_type=SourceType.OFFICIAL_DOCS,
        title="Registries - Forge Docs",
        publisher="MinecraftForge",
        minecraft_version="1.21.x",
        loader=Loader.FORGE,
        verification=Verification.VERIFIED,
        metadata=_topics("registry", "worldgen"),
    ),
    SourceSpec(
        url="https://docs.minecraftforge.net/en/latest/resources/server/tags",
        source_type=SourceType.OFFICIAL_DOCS,
        title="Tags - Forge Docs",
        publisher="MinecraftForge",
        minecraft_version="1.21.x",
        loader=Loader.FORGE,
        verification=Verification.VERIFIED,
        metadata=_topics("tags", "biome", "worldgen"),
    ),
    SourceSpec(
        url="https://docs.minecraftforge.net/en/1.20.x/resources/server/tags",
        source_type=SourceType.OFFICIAL_DOCS,
        title="Tags - Forge Docs 1.20.x",
        publisher="MinecraftForge",
        minecraft_version="1.20.x",
        loader=Loader.FORGE,
        verification=Verification.VERIFIED,
        metadata=_topics("tags", "biome", "worldgen"),
    ),
    SourceSpec(
        url="https://docs.minecraftforge.net/en/1.20.x/concepts/registries/",
        source_type=SourceType.OFFICIAL_DOCS,
        title="Registries - Forge Docs 1.20.x",
        publisher="MinecraftForge",
        minecraft_version="1.20.x",
        loader=Loader.FORGE,
        verification=Verification.VERIFIED,
        metadata=_topics("registry", "registration", "deferredregister", "biome"),
    ),
    SourceSpec(
        url="https://docs.minecraftforge.net/en/1.20.x/datagen/server/datapackregistries/",
        source_type=SourceType.OFFICIAL_DOCS,
        title="Datapack Registry Object Generation - Forge Docs 1.20.x",
        publisher="MinecraftForge",
        minecraft_version="1.20.x",
        loader=Loader.FORGE,
        verification=Verification.VERIFIED,
        metadata=_topics(
            "datagen", "configured_feature", "placed_feature", "registrysetbuilder",
            "datapackbuiltinentriesprovider", "worldgen",
        ),
    ),
    # Java technical knowledge.
    SourceSpec(
        url="https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/lang/Object.html",
        source_type=SourceType.JAVA_DOCS,
        title="Object - Java SE 21 API",
        publisher="Oracle",
        minecraft_version="general",
        loader=Loader.JAVA,
        verification=Verification.VERIFIED,
        metadata=_topics("java", "api"),
    ),
    SourceSpec(
        url="https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/util/List.html",
        source_type=SourceType.JAVA_DOCS,
        title="List - Java SE 21 API",
        publisher="Oracle",
        minecraft_version="general",
        loader=Loader.JAVA,
        verification=Verification.VERIFIED,
        metadata=_topics("java", "collections"),
    ),
    SourceSpec(
        url="https://docs.oracle.com/javase/tutorial/java/generics/index.html",
        source_type=SourceType.JAVA_DOCS,
        title="Generics - Java Tutorials",
        publisher="Oracle",
        minecraft_version="general",
        loader=Loader.JAVA,
        verification=Verification.VERIFIED,
        metadata=_topics("java", "generics"),
    ),
    # Gradle technical knowledge.
    SourceSpec(
        url="https://docs.gradle.org/current/userguide/userguide.html",
        source_type=SourceType.GRADLE_DOCS,
        title="Gradle User Manual",
        publisher="Gradle",
        minecraft_version="general",
        loader=Loader.GRADLE,
        verification=Verification.VERIFIED,
        metadata=_topics("gradle", "build"),
    ),
    SourceSpec(
        url="https://docs.gradle.org/current/userguide/java_plugin.html",
        source_type=SourceType.GRADLE_DOCS,
        title="Java Plugin - Gradle",
        publisher="Gradle",
        minecraft_version="general",
        loader=Loader.GRADLE,
        verification=Verification.VERIFIED,
        metadata=_topics("gradle", "java", "build"),
    ),
    SourceSpec(
        url="https://docs.gradle.org/current/userguide/building_java_projects.html",
        source_type=SourceType.GRADLE_DOCS,
        title="Building Java Projects - Gradle",
        publisher="Gradle",
        minecraft_version="general",
        loader=Loader.GRADLE,
        verification=Verification.VERIFIED,
        metadata=_topics("gradle", "java", "build"),
    ),
    # Official loader source code.
    SourceSpec(
        url="https://github.com/MinecraftForge/MinecraftForge",
        source_type=SourceType.GITHUB,
        title="MinecraftForge 1.20.x world code",
        publisher="MinecraftForge",
        minecraft_version="1.20.x",
        loader=Loader.FORGE,
        verification=Verification.VERIFIED,
        metadata={
            "repo": "MinecraftForge/MinecraftForge",
            "ref": "1.20.x",
            "paths": ["src/main/java/net/minecraftforge/common/world/"],
            "extensions": [".java"],
            "max_files": 10,
            **_topics("forge", "worldgen", "biome", "source"),
        },
    ),
    SourceSpec(
        url="https://github.com/MinecraftForge/MinecraftForge",
        source_type=SourceType.GITHUB,
        title="Forge 1.20.x biome registry",
        publisher="MinecraftForge",
        minecraft_version="1.20.x",
        loader=Loader.FORGE,
        verification=Verification.VERIFIED,
        metadata={
            "repo": "MinecraftForge/MinecraftForge",
            "ref": "1.20.x",
            "paths": [
                "src/main/java/net/minecraftforge/registries/ForgeRegistries.java",
            ],
            "extensions": [".java"],
            "max_files": 1,
            **_topics("forge", "biome", "registry", "registration", "source"),
        },
    ),
    SourceSpec(
        url="https://github.com/MinecraftForge/MinecraftForge",
        source_type=SourceType.GITHUB,
        title="Forge 1.20.x biome modifier example",
        publisher="MinecraftForge",
        minecraft_version="1.20.x",
        loader=Loader.FORGE,
        verification=Verification.VERIFIED,
        metadata={
            "repo": "MinecraftForge/MinecraftForge",
            "ref": "1.20.x",
            "paths": [
                "src/test_old/java/net/minecraftforge/debug/world/BiomeModifierTest.java",
            ],
            "extensions": [".java"],
            "max_files": 1,
            **_topics(
                "forge", "biome_modifier", "configured_feature", "placed_feature",
                "climate", "effects", "tree", "datagen", "source",
            ),
        },
    ),
    SourceSpec(
        url="https://github.com/MinecraftForge/MinecraftForge",
        source_type=SourceType.GITHUB,
        title="Forge 1.20.x Biome source patch",
        publisher="MinecraftForge",
        minecraft_version="1.20.x",
        loader=Loader.FORGE,
        verification=Verification.VERIFIED,
        metadata={
            "repo": "MinecraftForge/MinecraftForge",
            "ref": "1.20.x",
            "paths": [
                "patches/minecraft/net/minecraft/world/level/biome/Biome.java.patch",
            ],
            "extensions": [".patch"],
            "max_files": 1,
            **_topics("forge", "biome", "climate", "effects", "source"),
        },
    ),
    SourceSpec(
        url="https://github.com/neoforged/NeoForge",
        source_type=SourceType.GITHUB,
        title="NeoForge 1.21.1 world code",
        publisher="NeoForged",
        minecraft_version="1.21.1",
        loader=Loader.NEOFORGE,
        verification=Verification.VERIFIED,
        metadata={
            "repo": "neoforged/NeoForge",
            "ref": "1.21.1",
            "paths": ["src/main/java/net/neoforged/neoforge/common/world/"],
            "extensions": [".java"],
            "max_files": 10,
            **_topics("neoforge", "worldgen", "biome", "source"),
        },
    ),
    SourceSpec(
        url="https://github.com/neoforged/NeoForge",
        source_type=SourceType.GITHUB,
        title="NeoForge 1.21.1 biome modifier example",
        publisher="NeoForged",
        minecraft_version="1.21.1",
        loader=Loader.NEOFORGE,
        verification=Verification.VERIFIED,
        metadata={
            "repo": "neoforged/NeoForge",
            "ref": "1.21.1",
            "paths": [
                "tests/src/main/java/net/neoforged/neoforge/oldtest/world/BiomeModifierTest.java",
            ],
            "extensions": [".java"],
            "max_files": 1,
            **_topics(
                "neoforge", "biome_modifier", "configured_feature", "placed_feature",
                "climate", "effects", "tree", "datagen", "source",
            ),
        },
    ),
    SourceSpec(
        url="https://github.com/neoforged/NeoForge",
        source_type=SourceType.GITHUB,
        title="NeoForge 1.21.1 Biome source patch",
        publisher="NeoForged",
        minecraft_version="1.21.1",
        loader=Loader.NEOFORGE,
        verification=Verification.VERIFIED,
        metadata={
            "repo": "neoforged/NeoForge",
            "ref": "1.21.1",
            "paths": [
                "patches/net/minecraft/world/level/biome/Biome.java.patch",
            ],
            "extensions": [".patch"],
            "max_files": 1,
            **_topics("neoforge", "biome", "climate", "effects", "source"),
        },
    ),
    SourceSpec(
        url="https://github.com/neoforged/NeoForge",
        source_type=SourceType.GITHUB,
        title="NeoForge 1.21.1 biome modifier registries",
        publisher="NeoForged",
        minecraft_version="1.21.1",
        loader=Loader.NEOFORGE,
        verification=Verification.VERIFIED,
        metadata={
            "repo": "neoforged/NeoForge",
            "ref": "1.21.1",
            "paths": [
                "src/main/java/net/neoforged/neoforge/registries/NeoForgeRegistries.java",
            ],
            "extensions": [".java"],
            "max_files": 1,
            **_topics("neoforge", "biome_modifier", "registry", "source"),
        },
    ),
    # YouTube tutorial transcript excerpts (unverified).
    SourceSpec(
        url="https://www.youtube.com/watch?v=_eJEh5riZbY",
        source_type=SourceType.YOUTUBE,
        title="NeoForge Modding Tutorial - Minecraft 1.21.1: Basic World Gen Setup | #33",
        publisher="Modding by Kaupenjoe",
        minecraft_version="1.21.1",
        loader=Loader.NEOFORGE,
        verification=Verification.UNVERIFIED,
        metadata={
            "channel": "Modding by Kaupenjoe",
            "video_title": "NeoForge Modding Tutorial - Minecraft 1.21.1: Basic World Gen Setup | #33",
            "transcript_path": _transcript(
                "neoforge_1.21.1_basic_worldgen_33.txt"
            ),
            "transcript_scope": "excerpt",
            **_topics("neoforge", "worldgen", "configured_feature", "placed_feature"),
        },
    ),
    SourceSpec(
        url="https://www.youtube.com/watch?v=UBYntJHQmgA",
        source_type=SourceType.YOUTUBE,
        title="NeoForge Modding Tutorial - Minecraft 1.21.1: Custom Tree | #35",
        publisher="Modding by Kaupenjoe",
        minecraft_version="1.21.1",
        loader=Loader.NEOFORGE,
        verification=Verification.UNVERIFIED,
        metadata={
            "channel": "Modding by Kaupenjoe",
            "video_title": "NeoForge Modding Tutorial - Minecraft 1.21.1: Custom Tree | #35",
            "transcript_path": _transcript(
                "neoforge_1.21.1_custom_tree_35.txt"
            ),
            "transcript_scope": "excerpt",
            **_topics("neoforge", "tree", "configured_feature", "worldgen"),
        },
    ),
    SourceSpec(
        url="https://www.youtube.com/watch?v=nZC176FOMX8",
        source_type=SourceType.YOUTUBE,
        title="NeoForge Modding Tutorial - Minecraft 1.21.1: Bush Generation | #38",
        publisher="Modding by Kaupenjoe",
        minecraft_version="1.21.1",
        loader=Loader.NEOFORGE,
        verification=Verification.UNVERIFIED,
        metadata={
            "channel": "Modding by Kaupenjoe",
            "video_title": "NeoForge Modding Tutorial - Minecraft 1.21.1: Bush Generation | #38",
            "transcript_path": _transcript(
                "neoforge_1.21.1_bush_generation_38.txt"
            ),
            "transcript_scope": "excerpt",
            **_topics("neoforge", "vegetation", "biome_modifier", "worldgen"),
        },
    ),
    SourceSpec(
        url="https://www.youtube.com/watch?v=ocWfvR5ovrM",
        source_type=SourceType.YOUTUBE,
        title="Forge Modding Tutorial - Minecraft 1.20.1: CUSTOM BIOMES | #43",
        publisher="Modding by Kaupenjoe",
        minecraft_version="1.20.1",
        loader=Loader.FORGE,
        verification=Verification.UNVERIFIED,
        metadata={
            "channel": "Modding by Kaupenjoe",
            "video_title": "Forge Modding Tutorial - Minecraft 1.20.1: CUSTOM BIOMES | #43",
            "transcript_path": _transcript("forge_1.20.1_custom_biomes_43.txt"),
            "transcript_scope": "excerpt",
            **_topics("forge", "biome", "terrablender", "worldgen"),
        },
    ),
)


def catalog_specs() -> tuple[SourceSpec, ...]:
    return CATALOG


def filter_catalog(only: str | None = None) -> tuple[SourceSpec, ...]:
    if not only:
        return CATALOG
    needle = only.strip().lower()
    return tuple(
        spec
        for spec in CATALOG
        if needle in spec.url.lower() or needle in spec.title.lower()
    )
