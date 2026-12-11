package com.example.neoforge;

import net.minecraft.core.registries.Registries;
import net.minecraft.world.level.biome.Biome;
import net.neoforged.bus.api.IEventBus;
import net.neoforged.fml.common.Mod;
import net.neoforged.neoforge.registries.DeferredRegister;

@Mod(ExampleNeoForgeMod.MOD_ID)
public final class ExampleNeoForgeMod {
    public static final String MOD_ID = "exampleneoforge";
    public static final DeferredRegister<Biome> BIOMES =
        DeferredRegister.create(Registries.BIOME, MOD_ID);

    public ExampleNeoForgeMod(IEventBus modEventBus) {
        BIOMES.register(modEventBus);
    }
}
