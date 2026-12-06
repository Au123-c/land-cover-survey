"""内部回调（契约 §5）：推理服务完成后回写结果。

调用方是 inference 容器，只靠 X-Internal-Token 认证，不走用户 JWT。
"""
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db.models import Inference
from app.deps import get_db
from app.errors import AppError, not_found
from app.schemas import InferCallback

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/internal", tags=["internal"])


def _check_token(token: str | None) -> None:
    if not settings.INTERNAL_TOKEN:
        return
    if token != settings.INTERNAL_TOKEN:
        raise AppError(403, "FORBIDDEN", "内部令牌无效")


@router.post("/infer/{inference_id}/done", status_code=200, summary="推理完成回调")
def infer_done(
    inference_id: UUID,
    body: InferCallback,
    x_internal_token: str | None = Header(None, alias="X-Internal-Token"),
    db: Session = Depends(get_db),
):
    _check_token(x_internal_token)
    row = db.get(Inference, inference_id)
    if row is None:
        raise not_found("推理任务")

    if row.status == "cancelled":
        logger.info("推理 %s 已取消，丢弃结果", inference_id)
        return {"status": "ignored"}

    now = datetime.now(timezone.utc)
    if body.status == "failed":
        row.status = "failed"
        row.error = (body.error or "推理失败")[:500]
        row.finished_at = now
        db.commit()
        return {"status": "failed"}

    features = body.features
    payload = None
    if features is not None:
        payload = features.model_dump() if hasattr(features, "model_dump") else features
    result_dir = Path(settings.RESULT_DIR)
    result_dir.mkdir(parents=True, exist_ok=True)
    result_path = result_dir / f"{inference_id}.geojson"
    result_path.write_text(
        json.dumps(payload or {"type": "FeatureCollection", "features": []}, ensure_ascii=False),
        encoding="utf-8",
    )

    row.result_path = str(result_path)
    row.status = "succeeded"
    row.patches_done = int(row.patches_total or 0)
    row.current_patch = int(row.patches_total or 0)
    row.finished_at = now
    db.commit()
    return {"status": "succeeded"}


@router.get("/health", summary="内部健康检查")
def health():
    return {"status": "ok"}
