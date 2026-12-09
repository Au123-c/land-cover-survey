package com.lailcs.inference;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;

@Component
final class LandCoverModels {
    static final String DEFAULT = "hrnet_w32_loveda";

    record Model(String id, String name, String referenceUrl, Path weights, int outputChannels) {
        boolean installed() { return Files.isRegularFile(weights); }
    }

    private final List<Model> models;
    private final Model defaultModel;

    LandCoverModels(@Value("${LAND_COVER_MODEL_PATH:/models/hrnet-w32-loveda.onnx}") String defaultPath) {
        Path hrnet = Path.of(defaultPath);
        models = List.of(new Model(DEFAULT, "HRNet-W32 · LoveDA",
                        "https://doi.org/10.1109/TPAMI.2020.2983686", hrnet, 7),
                new Model("unetformer_loveda_course", "UNetFormer · LoveDA（课设复训）",
                        "https://doi.org/10.1016/j.isprsjprs.2022.06.008", hrnet.resolveSibling("unetformer-loveda.onnx"), 7),
                new Model("aic_b18000_ema", "B18000 EMA · 自训练竞赛模型", "",
                        hrnet.resolveSibling("b18000-ema.onnx"), 8));
        defaultModel = models.stream().filter(Model::installed).findFirst().orElse(models.get(0));
    }

    List<Model> all() { return models; }

    Model find(String id) {
        return models.stream().filter(model -> model.id().equals(id)).findFirst().orElse(null);
    }

    Model defaultModel() { return defaultModel; }
}
