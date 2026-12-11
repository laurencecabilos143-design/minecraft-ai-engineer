"""Tests for Java indexing, categories, search, and relationships."""

from __future__ import annotations

from pathlib import Path

from mcai.project.detection import inspect_project
from mcai.project.index import build_index, search_index

FIXTURES = Path(__file__).parent / "fixtures"


def test_indexes_forge_fixture_and_finds_minecraft_symbols():
    project = inspect_project(FIXTURES / "forge_1_20_1")
    index = build_index(project)
    assert len(index.files) == 3
    assert {item.name for item in index.types} == {
        "ExampleForgeMod",
        "ExampleBiome",
        "ExampleTreeFeature",
    }
    mod = index.find_type("ExampleForgeMod")
    assert mod is not None
    assert "mod_init" in mod.categories
    assert "blocks_items" in mod.categories
    assert {field.name for field in mod.fields} >= {"BLOCKS", "ITEMS", "EXAMPLE_BLOCK"}

    hits = search_index(index, "registerBiome")
    assert hits
    assert hits[0].kind == "method"
    assert hits[0].name == "ExampleBiome.registerBiome"

    category_hits = search_index(index, "biome", category="biome")
    assert category_hits
    assert all("biomes" in hit.categories for hit in category_hits)


def test_indexes_neoforge_biome_modifier_and_tree_categories():
    project = inspect_project(FIXTURES / "neoforge_1_21_1")
    index = build_index(project)
    modifier = index.find_type("ExampleBiomeModifier")
    assert modifier is not None
    assert modifier.kind == "record"
    assert modifier.implements == ("BiomeModifier",)
    assert "biomes" in modifier.categories
    tree = index.find_type("ExampleTreeFeature")
    assert tree is not None
    assert "trees" in tree.categories
    assert "worldgen" in tree.categories


def test_resolves_local_inheritance_and_import_relationships(tmp_path):
    (tmp_path / "build.gradle").write_text(
        "plugins { id 'java' }\n", encoding="utf-8"
    )
    source = tmp_path / "src" / "main" / "java" / "demo"
    source.mkdir(parents=True)
    (source / "Base.java").write_text(
        "package demo;\npublic class Base {}\n", encoding="utf-8"
    )
    (source / "Child.java").write_text(
        "package demo;\npublic class Child extends Base implements Runnable {\n"
        "  private Base parent;\n"
        "}\n",
        encoding="utf-8",
    )
    index = build_index(inspect_project(tmp_path))
    relations = {(item.from_type, item.kind, item.to_name, item.to_file) for item in index.relations}
    assert (
        "demo.Child",
        "extends",
        "Base",
        "src/main/java/demo/Base.java",
    ) in relations
    child = index.find_type("Child")
    assert child is not None
    assert child.fields[0].name == "parent"


def test_search_rejects_empty_query_and_bad_kind():
    index = build_index(inspect_project(FIXTURES / "forge_1_20_1"))
    try:
        search_index(index, "   ")
    except Exception as exc:
        assert "must not be empty" in str(exc)
    else:
        raise AssertionError("empty query should fail")
    try:
        search_index(index, "biome", kind="nope")
    except Exception as exc:
        assert "unknown search kind" in str(exc)
    else:
        raise AssertionError("bad kind should fail")
