package com.example.neoforge.worldgen;

import com.mojang.serialization.MapCodec;
import net.minecraft.core.Holder;
import net.minecraft.world.level.biome.Biome;
import net.neoforged.neoforge.common.world.BiomeModifier;
import net.neoforged.neoforge.common.world.ModifiableBiomeInfo;

public record ExampleBiomeModifier(String biome) implements BiomeModifier {
    public static final MapCodec<ExampleBiomeModifier> CODEC =
        MapCodec.unit(new ExampleBiomeModifier("example"));

    @Override
    public void modify(
        Holder<Biome> biome,
        Phase phase,
        ModifiableBiomeInfo.BiomeInfo.Builder builder
    ) {
    }

    @Override
    public MapCodec<? extends BiomeModifier> codec() {
        return CODEC;
    }
}
