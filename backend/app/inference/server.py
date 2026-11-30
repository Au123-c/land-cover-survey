"""【负责人 B】推理服务入口(FastAPI, 端口 8001)——签名已定,只填 TODO。
验收: MODEL_VARIANT=mock 时 POST /infer 返回 42 个 patch 的进度即可联调。
"""
import os

import numpy as np
from fastapi import FastAPI, HTTPException, status
from pydantic import BaseModel

app = FastAPI(title="LAI-LCS Inference", version="0.1.0")

MODEL_VARIANT = os.getenv("MODEL_VARIANT", "mock")   # mock | loveda
NUM_CLASSES = int(os.getenv("NUM_OUTPUT_CLASSES", "7"))
PATCH_SIZE = 1024
STRIDE = 512   # 50% 重叠


class InferRequest(BaseModel):
    task_id: str
    image_path: str
    # A 生成并传入(= backend inferences 表行 id),B 全程沿用:
    # 进度 channel 'infer:{inference_id}' 和回调 /internal/infer/{inference_id}/done 都用它,
    # B 不得自行生成——否则 A 的进度/回调对不上自己的数据库行(见 00-handoff-formats.md §1)
    inference_id: str


class InferAccepted(BaseModel):
    inference_id: str
    patches_total: int
    status: str = "running"


@app.get("/health")
async def health() -> dict:
    """TODO(B): 返回 {status, model_loaded, variant}。mock 恒 ok。"""
    return {"status": "ok", "model_loaded": MODEL_VARIANT == "mock", "variant": MODEL_VARIANT}


@app.post("/infer", response_model=InferAccepted, status_code=202)
async def infer(req: InferRequest) -> InferAccepted:
    """TODO(B) 三步:
    1) rasterio.open(image_path) -> 按 PATCH_SIZE/STRIDE 算 patches_total(见 tile.py)
    2) 逐 patch 推理(后台任务/线程),每片完成往 Redis channel 'infer:{inference_id}'
       发布 {"type":"progress","patches_done":n,"patches_total":m}(见 00-handoff-formats.md §1)
    3) 推理完成后把合并后的 features 调业务后端内部回调(00-handoff-formats.md §1 末尾)

    mock 分支(必须最先实现):
    mask = np.random.randint(0, NUM_CLASSES, (h, w), dtype=np.uint8) -> 走同一矢量化/回调链路
    注意: mock 与真模型同编码(0..6),+1 偏移统一在 vectorize_service 做(00-handoff-formats.md §2)
    """
    if MODEL_VARIANT == "mock":
        raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "TODO mock branch by B")
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "TODO loveda branch by B")


def _mock_mask(h: int, w: int) -> np.ndarray:
    """mock 专用:随机 7 类 mask,编码 0..6(与 mmseg 真模型一致,勿输出 1..7)。
    TODO(B): 让大块连通更真实,可用随机色块+高斯模糊。"""
    return np.random.randint(0, NUM_CLASSES, (h, w), dtype=np.uint8)
