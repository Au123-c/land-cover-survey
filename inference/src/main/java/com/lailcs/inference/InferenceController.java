package com.lailcs.inference;

import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.io.File;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.UUID;

/**
 * 推理内部接口（契约 §5）：
 * <ul>
 *   <li>GET /infer/health —— worker/运维探活；</li>
 *   <li>POST /infer —— worker 投喂一张影像，立刻 202，真正的推理在后台线程。</li>
 * </ul>
 * 立即返回是硬要求：真模型一张 2048×1536 的片子要几十秒，同步返回会让 Celery/worker 超时。
 */
@RestController
@RequestMapping
public class InferenceController {

    private final MockRunner mock;

    public InferenceController(MockRunner mock) {
        this.mock = mock;
    }

    @GetMapping("/infer/health")
    public Map<String, Object> health() {
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("status", "ok");
        body.put("model_variant", "mock");
        body.put("device", "cpu");
        body.put("model_loaded", true);
        return body;
    }

    @PostMapping("/infer")
    public ResponseEntity<Map<String, Object>> infer(@RequestBody MockRunner.InferRequest request) {
        File file = new File(request.imagePath());
        if (!file.exists()) {
            Map<String, Object> error = new LinkedHashMap<>();
            error.put("inference_id", request.inferenceId());
            error.put("patches_total", 0);
            error.put("error", "影像不存在：" + request.imagePath());
            return ResponseEntity.status(HttpStatus.NOT_FOUND).body(error);
        }
        int patches;
        try {
            patches = mock.readMeta(file).patchesTotal();
        } catch (Exception e) {
            patches = 1;
        }
        mock.runAsync(request);

        Map<String, Object> body = new LinkedHashMap<>();
        body.put("inference_id", request.inferenceId() == null ? UUID.randomUUID() : request.inferenceId());
        body.put("patches_total", patches);
        body.put("status", "running");
        return ResponseEntity.status(HttpStatus.ACCEPTED).body(body);
    }
}
