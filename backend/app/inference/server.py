"""【负责人 B】推理服务入口(FastAPI, 端口 8001)
要求:
- GET /health  -> {status, model_loaded, variant}
- POST /infer  -> {task_id, image_path},同步返回 patches_total,逐 patch 进度经 Redis 发布
- MODEL_VARIANT=mock 时返回随机 7 类 mask(第一阶段联调用,必须最先实现!)
- MODEL_VARIANT=loveda 时走 model_wrapper + slide window
"""
