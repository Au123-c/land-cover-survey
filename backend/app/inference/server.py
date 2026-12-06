"""推理服务（内部接口，契约 §5）。

MODEL_VARIANT=mock 时不加载任何模型，按契约 §5.2 造结果：
每个 1024×1024 patch 切成 8×8 网格随机分类，同类格 union 成多边形，
最后统一转成 EPSG:4326 并 +1 偏移到 1..7。
真模型实现见 app/inference/model_wrapper.py（P2 任务）。
"""
import json
import math
import os
import random
import threading
import time
from datetime import datetime, timezone

import numpy as np
import rasterio
import requests
from fastapi import FastAPI
from pydantic import BaseModel
from rasterio.warp import transform_geom
from shapely.geometry import MultiPolygon, box, mapping
from shapely.ops import unary_union

MODEL_VARIANT = os.getenv("MODEL_VARIANT", "mock")
NUM_CLASSES = 7                      # LoveDA 0..6，落库前 +1
PATCH = 1024
GRID = 8                             # 每 patch 8×8 格
PATCH_SLEEP = float(os.getenv("MOCK_PATCH_SLEEP", "0.3"))
MOCK_FAIL_RATE = float(os.getenv("MOCK_FAIL_RATE", "0"))
REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379/0")
INTERNAL_TOKEN = os.getenv("INTERNAL_TOKEN", "internal-token-change-me")

app = FastAPI(title="LAI-LCS inference", version="1.0.0")


class InferRequest(BaseModel):
    inference_id: str
    image_path: str | None = None
    model: str | None = None
    tta: bool = False
    callback_url: str | None = None


def _redis():
    import redis

    return redis.Redis.from_url(REDIS_URL, decode_responses=True)


@app.get("/infer/health")
def health():
    return {
        "status": "ok",
        "model_variant": MODEL_VARIANT,
        "device": "cpu" if MODEL_VARIANT == "mock" else "cuda",
        "model_loaded": False if MODEL_VARIANT == "mock" else True,
    }


@app.post("/infer", status_code=202)
def infer(body: InferRequest):
    if not body.image_path or not os.path.exists(body.image_path):
        # 没有影像也要给出 202 让 worker 走失败回调，避免它卡在轮询里
        _post_callback(
            body.callback_url,
            {"status": "failed", "error": "image not found", "elapsed_ms": 0, "features": None},
        )
        return {"inference_id": body.inference_id, "patches_total": 0}

    with rasterio.open(body.image_path) as ds:
        width, height = ds.width, ds.height
    nx = max(1, math.ceil(width / PATCH))
    ny = max(1, math.ceil(height / PATCH))
    total = nx * ny

    threading.Thread(
        target=_run_mock, args=(body, nx, ny, total), daemon=True
    ).start()
    return {"inference_id": body.inference_id, "patches_total": total}


def _post_callback(url: str | None, payload: dict) -> None:
    if not url:
        return
    try:
        requests.post(url, json=payload, headers={"X-Internal-Token": INTERNAL_TOKEN}, timeout=30)
    except requests.RequestException:
        pass


def _publish(inference_id: str, done: int, total: int, patch_index: int) -> None:
    try:
        _redis().publish(
            f"infer:progress:{inference_id}",
            json.dumps(
                {
                    "patches_done": done,
                    "patches_total": total,
                    "current_patch": patch_index,
                }
            ),
        )
    except Exception:
        pass


def _world_box(ds, col_off: int, row_off: int, width: float, height: float):
    """像素矩形 → 影像 CRS 下的世界坐标矩形。

    必须走 ds.transform（Affine）：直接把像素坐标当米数会让所有多边形落在
    经度 0 附近（实测出现过 [112.5, 0.0138] 这种荒谬坐标）。
    """
    tf = ds.transform
    xs, ys = [], []
    for col, row in (
        (col_off, row_off),
        (col_off + width, row_off),
        (col_off + width, row_off + height),
        (col_off, row_off + height),
    ):
        x, y = tf * (col, row)
        xs.append(x)
        ys.append(y)
    return box(min(xs), min(ys), max(xs), max(ys))


def _patch_features(ds, row_off: int, col_off: int, width: int, height: int) -> list[dict]:
    """一个 patch 内 8×8 随机分类，同类合并后返回 GeoJSON features（4326，class 1..7）。"""
    rng = np.random.default_rng()
    classes = rng.integers(0, NUM_CLASSES, (GRID, GRID))
    cell_w = width / GRID
    cell_h = height / GRID

    buckets: dict[int, list] = {}
    for gy in range(GRID):
        for gx in range(GRID):
            native = int(classes[gy, gx])
            px0 = col_off + gx * cell_w
            py0 = row_off + gy * cell_h
            buckets.setdefault(native, []).append(
                _world_box(ds, px0, py0, cell_w, cell_h)
            )

    features = []
    for native, cells in buckets.items():
        merged = unary_union(cells)
        if merged.is_empty:
            continue
        if merged.geom_type == "Polygon":
            merged = MultiPolygon([merged])
        geom_4326 = transform_geom(ds.crs, "EPSG:4326", mapping(merged))
        features.append(
            {
                "type": "Feature",
                "geometry": geom_4326,
                "properties": {
                    "class_id": native + 1,          # 唯一一次 +1，落在 vectorize 之后
                    "confidence": round(random.uniform(0.3, 0.99), 3),
                    "source": "ai",
                },
            }
        )
    return features


def _run_mock(body: InferRequest, nx: int, ny: int, total: int) -> None:
    started = time.time()
    try:
        if MOCK_FAIL_RATE and random.random() < MOCK_FAIL_RATE:
            raise RuntimeError("mock failure injected")

        features: list[dict] = []
        with rasterio.open(body.image_path) as ds:
            index = 0
            for row_i in range(ny):
                for col_i in range(nx):
                    row_off = row_i * PATCH
                    col_off = col_i * PATCH
                    width = min(PATCH, ds.width - col_off)
                    height = min(PATCH, ds.height - row_off)
                    features.extend(_patch_features(ds, row_off, col_off, width, height))
                    index += 1
                    _publish(body.inference_id, index, total, index)
                    time.sleep(PATCH_SLEEP)

        _post_callback(
            body.callback_url,
            {
                "status": "succeeded",
                "error": None,
                "elapsed_ms": int((time.time() - started) * 1000),
                "features": {"type": "FeatureCollection", "features": features},
            },
        )
    except Exception as exc:  # noqa: BLE001
        _post_callback(
            body.callback_url,
            {
                "status": "failed",
                "error": str(exc)[:400],
                "elapsed_ms": int((time.time() - started) * 1000),
                "features": None,
            },
        )
        _publish(body.inference_id, 0, total, 0)
