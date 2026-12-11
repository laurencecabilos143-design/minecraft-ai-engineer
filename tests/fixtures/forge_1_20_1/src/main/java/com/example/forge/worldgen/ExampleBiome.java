package com.example.forge.worldgen;

import net.minecraft.core.Holder;
import net.minecraft.world.level.biome.Biome;
import net.minecraftforge.common.BiomeManager;

public final class ExampleBiome {
    public static final String BIOME_PATH =
        "data/exampleforge/worldgen/biome/example_biome.json";

    private ExampleBiome() {
    }

    public static void registerBiome(Holder<Biome> biome) {
        BiomeManager.addAdditionalOverworldBiomes(biome);
    }
}
