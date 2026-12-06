"""推理编排与进度（契约 16–19、内部回调 §5）。

设计：
- POST /infer 立即建好 inferences 行（queued）并把任务转 inferring，然后才投 Celery，
  前端 2 秒轮询 GET /progress 立刻能看到状态
- 进度由 inferences 行的 patches_done/patches_total 聚合，没有 percent 列
- 全部影像成功后合并成一个版本（change_type=ai_infer）再转 reviewing
"""
import json
import logging
import math
from datetime import datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Image, Inference, Task
from app.errors import AppError, not_found
from app.schemas import ProgressImage, ProgressOut, StatsOut  # noqa: F401  (StatsOut 仅为类型示意)
from app.task_state import ensure_action, transition

logger = logging.getLogger(__name__)

ACTIVE = ("queued", "running")


# ---------------------------------------------------------------- 启动


def start_inference(
    db: Session,
    task: Task,
    *,
    model: str,
    tta: bool,
    image_ids: list[UUID] | None = None,
) -> tuple[UUID, list[UUID], int]:
    """返回 (batch_id, inference_ids, patches_total)。"""
    ensure_action(task, "infer")

    stmt = select(Image).where(Image.task_id == task.id).order_by(Image.created_at.asc())
    if image_ids:
        stmt = stmt.where(Image.id.in_(image_ids))
    images = list(db.execute(stmt).scalars())
    if not images:
        raise AppError(409, "TASK_STATE_INVALID", "任务没有影像，无法启动分析")

    batch_id = uuid4()
    created: list[Inference] = []
    total_patches = 0
    for image in images:
        patches = int(image.patches_count or 1)
        total_patches += patches
        inference = Inference(
            task_id=task.id,
            image_id=image.id,
            batch_id=batch_id,
            status="queued",
            model=model,
            tta=tta,
            patches_total=patches,
            patches_done=0,
            current_patch=0,
        )
        db.add(inference)
        created.append(inference)

    transition(task, "inferring")
    db.flush()
    return batch_id, [i.id for i in created], total_patches


def enqueue(task_id: str, batch_id: str) -> None:
    """投 Celery。放在业务代码里懒加载，避免 router 直接依赖 worker 模块。"""
    from app.tasks.inference_task import run_task_inference

    run_task_inference.delay(task_id, batch_id)


# ---------------------------------------------------------------- 进度


def _aggregate_status(rows: list[Inference], task_status: str) -> str | None:
    if not rows:
        return None
    statuses = [r.status for r in rows]
    if "running" in statuses:
        return "running"
    if "queued" in statuses:
        return "queued"
    if "failed" in statuses:
        return "failed"
    if "cancelled" in statuses:
        return "cancelled"
    if all(s == "succeeded" for s in statuses):
        # 契约 §4.4：所有影像都写库完成、任务也已转 reviewing 才算 succeeded。
        # 中间那一小段（结果已回写、commit_results 还没提交版本）必须仍报 running，
        # 否则前端会在版本号还是 0 的时候就以为推理结束了（实测踩到过）。
        return "succeeded" if task_status == "reviewing" else "running"
    return None


def get_progress(db: Session, task: Task) -> ProgressOut:
    batch_id = db.execute(
        select(Inference.batch_id)
        .where(Inference.task_id == task.id)
        .order_by(Inference.created_at.desc(), Inference.id.desc())
        .limit(1)
    ).scalar_one_or_none()

    rows: list[Inference] = []
    if batch_id is not None:
        rows = list(
            db.execute(
                select(Inference)
                .where(Inference.task_id == task.id, Inference.batch_id == batch_id)
                .order_by(Inference.created_at.asc())
            ).scalars()
        )

    total = sum(int(r.patches_total or 0) for r in rows)
    done = sum(int(r.patches_done or 0) for r in rows)
    status = _aggregate_status(rows, task.status)

    percent = 0
    if total > 0:
        percent = int(math.floor(done / total * 100))
    if status != "succeeded" and percent > 99:
        percent = 99
    if status is None:
        percent = 0

    started = min((r.started_at for r in rows if r.started_at), default=None)
    finished = max((r.finished_at for r in rows if r.finished_at), default=None)

    eta = None
    if started and done > 0 and total > done:
        elapsed = (datetime.now(timezone.utc) - started).total_seconds()
        eta = int(elapsed / done * (total - done))

    current_image_id = None
    current_patch = None
    running = next((r for r in rows if r.status == "running"), None)
    if running is not None:
        current_image_id = running.image_id
        current_patch = running.current_patch

    error = next((r.error for r in rows if r.status == "failed" and r.error), None)

    return ProgressOut(
        task_id=task.id,
        status=status,
        percent=percent,
        patches_total=total,
        patches_done=done,
        current_image_id=current_image_id,
        current_patch=current_patch,
        eta_seconds=eta,
        error=error,
        started_at=started,
        finished_at=finished,
        images=[
            ProgressImage(
                image_id=r.image_id,
                inference_id=r.id,
                status=r.status,
                patches_total=int(r.patches_total or 0),
                patches_done=int(r.patches_done or 0),
            )
            for r in rows
        ],
    )


# ---------------------------------------------------------------- 取消


def cancel_inference(db: Session, task: Task) -> Task:
    ensure_action(task, "cancel")
    batch_id = db.execute(
        select(Inference.batch_id)
        .where(Inference.task_id == task.id)
        .order_by(Inference.created_at.desc(), Inference.id.desc())
        .limit(1)
    ).scalar_one_or_none()
    if batch_id is not None:
        for row in db.execute(
            select(Inference).where(
                Inference.task_id == task.id,
                Inference.batch_id == batch_id,
                Inference.status.in_(ACTIVE),
            )
        ).scalars():
            row.status = "cancelled"
            row.finished_at = datetime.now(timezone.utc)
    transition(task, "uploading")
    db.flush()
    return task


# ---------------------------------------------------------------- 结果入库


def commit_results(db: Session, task: Task, batch_id: UUID, change_log: str | None = None) -> int:
    """把本批次所有 succeeded 影像的 features 合并，写成一个版本并转 reviewing。"""
    if task.status != "inferring":
        return task.current_version

    rows = list(
        db.execute(
            select(Inference).where(
                Inference.task_id == task.id,
                Inference.batch_id == batch_id,
                Inference.status == "succeeded",
            )
        ).scalars()
    )

    ops: list[dict] = []
    for row in rows:
        if not row.result_path:
            logger.warning("inference %s 没有 result_path，跳过", row.id)
            continue
        try:
            with open(row.result_path, "r", encoding="utf-8") as fh:
                payload = json.load(fh)
        except OSError as exc:
            # 文件读不到通常意味着 worker 与 backend/inference 没有共享 /data 卷，
            # 静默 continue 会写出版本号为 0 的空结果，这里必须显式失败
            raise RuntimeError(f"读取推理结果失败 {row.result_path}: {exc}") from exc
        for feature in payload.get("features", []):
            props = feature.get("properties") or {}
            if not props.get("class_id"):
                continue
            ops.append(
                {
                    "op": "create",
                    "feature_id": str(uuid4()),
                    "class_id": int(props["class_id"]),
                    "confidence": props.get("confidence"),
                    "geometry": feature.get("geometry"),
                    "source": "ai",
                }
            )

    if rows and not ops:
        raise RuntimeError("推理结果为空：没有任何可落库的图斑")

    version = task.current_version
    if ops:
        from app.services import polygon_service

        version, _affected = polygon_service.commit(
            db,
            task.id,
            int(task.current_version),
            "ai_infer",
            change_log or f"AI 推理完成（{len(ops)} 个图斑）",
            None,
            ops,
        )
    transition(task, "reviewing")
    db.flush()
    return version


def mark_failed(db: Session, task: Task, batch_id: UUID, message: str) -> None:
    now = datetime.now(timezone.utc)
    for row in db.execute(
        select(Inference).where(
            Inference.task_id == task.id,
            Inference.batch_id == batch_id,
            Inference.status.in_(ACTIVE),
        )
    ).scalars():
        row.status = "failed"
        row.error = message[:500]
        row.finished_at = now
    if task.status == "inferring":
        transition(task, "failed")
    db.flush()


def get_inference(db: Session, inference_id: UUID) -> Inference:
    row = db.get(Inference, inference_id)
    if row is None:
        raise not_found("推理任务")
    return row
