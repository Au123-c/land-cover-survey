"""推理编排 worker（契约 §4.4 / guide §4.4）。

一个任务一批（batch）：
- 逐张影像串行推理，先订阅 Redis 进度频道，再 POST /infer（顺序不能反，否则丢消息）
- 全部成功后才把本批 features 合并成一个版本（change_type=ai_infer）并转 reviewing
- 任何一张失败 → 整批 failed，任务也 failed，前端能拿到 error
"""
import json
import logging
import time
from datetime import datetime, timezone
from uuid import UUID

import redis
import requests
from sqlalchemy import select

from app.config import settings
from app.db.database import sync_session
from app.db.models import Image, Inference, Task
from app.services import inference_service
from app.tasks.celery_app import celery_app

logger = logging.getLogger(__name__)
CHANNEL = "infer:progress:{}"


def _now():
    return datetime.now(timezone.utc)


def _redis():
    return redis.Redis.from_url(settings.REDIS_URL, decode_responses=True)


@celery_app.task(bind=True, autoretry_for=(requests.RequestException,), retry_backoff=True, max_retries=3)
def run_task_inference(self, task_id: str, batch_id: str):
    task = None
    with sync_session() as db:
        try:
            task = db.get(Task, UUID(task_id))
            if task is None:
                logger.warning("任务 %s 不存在，跳过推理", task_id)
                return
            if task.status != "inferring":
                logger.info("任务 %s 状态为 %s，放弃本批 %s", task_id, task.status, batch_id)
                return

            rows = list(
                db.execute(
                    select(Inference)
                    .where(Inference.task_id == task.id, Inference.batch_id == UUID(batch_id))
                    .order_by(Inference.created_at.asc(), Inference.id.asc())
                ).scalars()
            )
            for row in rows:
                if row.status in ("succeeded", "cancelled"):
                    continue
                if row.status == "failed":
                    inference_service.mark_failed(db, task, UUID(batch_id), row.error or "推理失败")
                    db.commit()
                    return
                ok = _run_one(db, task, row)
                if not ok:
                    inference_service.mark_failed(
                        db, task, UUID(batch_id), row.error or "推理失败"
                    )
                    db.commit()
                    return

            db.refresh(task)
            if task.status != "inferring":
                logger.info("任务 %s 已不在 inferring，丢弃结果", task_id)
                return
            version = inference_service.commit_results(db, task, UUID(batch_id))
            db.commit()
            logger.info("任务 %s 推理完成，生成版本 v%s", task_id, version)
        except Exception as exc:  # noqa: BLE001
            logger.exception("推理批次失败 task=%s batch=%s", task_id, batch_id)
            if task is not None:
                inference_service.mark_failed(db, task, UUID(batch_id), str(exc))
                db.commit()
            raise


def _run_one(db, task: Task, row: Inference) -> bool:
    """推理一张影像；成功返回 True（失败原因写进 row.error）。"""
    client = _redis()
    pubsub = client.pubsub()
    pubsub.subscribe(CHANNEL.format(row.id))

    row.status = "running"
    row.started_at = _now()
    row.patches_done = 0
    row.current_patch = 0
    db.commit()

    image = db.get(Image, row.image_id)
    payload = {
        "inference_id": str(row.id),
        "image_path": image.file_path if image else None,
        "model": row.model or settings.DEFAULT_MODEL,
        "tta": bool(row.tta),
        "callback_url": f"{settings.BACKEND_INTERNAL_URL}/internal/infer/{row.id}/done",
    }
    try:
        resp = requests.post(
            f"{settings.INFERENCE_URL}/infer", json=payload, timeout=30
        )
        resp.raise_for_status()
    except requests.RequestException as exc:
        row.status = "failed"
        row.error = f"推理服务不可用: {exc}"[:500]
        row.finished_at = _now()
        db.commit()
        return False

    deadline = time.time() + settings.INFER_TIMEOUT_SECONDS
    while time.time() < deadline:
        message = pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
        if message and message.get("type") == "message":
            try:
                data = json.loads(message["data"])
            except (TypeError, ValueError):
                data = {}
            row.patches_done = int(data.get("patches_done") or row.patches_done or 0)
            row.current_patch = int(data.get("current_patch") or row.current_patch or 0)
            if data.get("patches_total"):
                row.patches_total = int(data["patches_total"])
            db.commit()
        db.refresh(row)
        if row.status in ("succeeded", "failed", "cancelled"):
            if row.status == "succeeded" and row.patches_total:
                row.patches_done = int(row.patches_total)
                db.commit()
            return row.status == "succeeded"

    row.status = "failed"
    row.error = "推理超时"
    row.finished_at = _now()
    db.commit()
    return False
