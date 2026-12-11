"""Tests for the structural Java parser."""

from __future__ import annotations

from mcai.project.java import JavaParser, classify_java_text, mask_java

SOURCE = '''package com.example.demo;

import java.util.List;
import static java.util.Collections.emptyList;
import net.minecraft.world.level.biome.Biome;

@Mod("demo")
public final class DemoMod extends BaseMod implements Runnable {
    private static final String NAME = "Demo } // not a brace";
    // class Fake {}
    public static final List<String> VALUES = List.of("a", "b");
    private final int count = 1;

    public DemoMod() {
    }

    @SubscribeEvent
    public void onEvent(final Object event) {
        String local = "{ not a block }";
        if (local.isEmpty()) {
            return;
        }
    }

    private static final class Nested implements Runnable {
        public void run() {
        }
    }
}
'''

RECORD = '''package com.example.demo;

public record BiomeSpec(String id, int weight) implements Named {
    public String key() {
        return id;
    }
}
'''


def test_mask_java_ignores_comments_and_literals():
    masked = mask_java(SOURCE)
    assert "class Fake" not in masked
    assert "not a brace" not in masked
    assert masked.count("{") == masked.count("}")


def test_parser_extracts_package_imports_types_and_members():
    parsed = JavaParser().parse_source(SOURCE, "DemoMod.java")
    assert parsed.package == "com.example.demo"
    assert parsed.imports == (
        "java.util.List",
        "net.minecraft.world.level.biome.Biome",
    )
    assert parsed.static_imports == ("java.util.Collections.emptyList",)
    assert [item.name for item in parsed.types] == ["DemoMod", "Nested"]

    outer = parsed.types[0]
    assert outer.qualified_name == "com.example.demo.DemoMod"
    assert outer.kind == "class"
    assert outer.extends == ("BaseMod",)
    assert outer.implements == ("Runnable",)
    assert outer.annotations == ("Mod",)
    assert "mod_init" in outer.categories
    assert "events" in outer.categories
    assert outer.line == 8

    fields = {field.name: field for field in outer.fields}
    assert set(fields) == {"NAME", "VALUES", "count"}
    assert fields["NAME"].type == "String"
    assert fields["VALUES"].type == "List<String>"
    assert fields["count"].type == "int"

    methods = {method.name: method for method in outer.methods}
    assert set(methods) == {"DemoMod", "onEvent"}
    assert methods["DemoMod"].constructor is True
    assert methods["onEvent"].return_type == "void"
    assert methods["onEvent"].parameters == ("final Object event",)
    assert methods["onEvent"].annotations == ("SubscribeEvent",)
    assert methods["onEvent"].end_line > methods["onEvent"].line

    nested = parsed.types[1]
    assert nested.parent == "DemoMod"
    assert nested.qualified_name == "com.example.demo.DemoMod.Nested"
    assert nested.implements == ("Runnable",)
    assert [method.name for method in nested.methods] == ["run"]


def test_parser_handles_record_components_and_implements():
    parsed = JavaParser().parse_source(RECORD, "BiomeSpec.java")
    record = parsed.types[0]
    assert record.kind == "record"
    assert record.name == "BiomeSpec"
    assert record.implements == ("Named",)
    assert record.methods[0].name == "key"
    assert record.methods[0].return_type == "String"


def test_classify_java_text_recognizes_minecraft_areas():
    categories = classify_java_text(
        "BiomeModifier biome; ConfiguredFeature<Feature> feature; TreeConfiguration tree;"
    )
    assert "biomes" in categories
    assert "worldgen" in categories
    assert "trees" in categories


def test_unbalanced_source_is_flagged_but_parseable():
    parsed = JavaParser().parse_source("package x; public class Broken {", "Broken.java")
    assert any("Unbalanced braces" in warning for warning in parsed.warnings)
    assert parsed.types[0].name == "Broken"
