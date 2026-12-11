package com.example.neoforge.worldgen;

import net.minecraft.world.level.levelgen.feature.Feature;
import net.minecraft.world.level.levelgen.feature.configurations.TreeConfiguration;

public final class ExampleTreeFeature extends Feature<TreeConfiguration> {
    public ExampleTreeFeature() {
        super(TreeConfiguration.CODEC);
    }

    @Override
    public boolean place(Object context) {
        return false;
    }
}
