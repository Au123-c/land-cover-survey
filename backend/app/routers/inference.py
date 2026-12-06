"""推理编排（契约 16–19）。"""
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.models import User
from app.deps import get_current_user, get_db
from app.schemas import InferAccepted, InferStart, ProgressOut, TaskOut
from app.services import inference_service, task_service

router = APIRouter(tags=["inference"])


def _progress_of(db: Session, task) -> ProgressOut:
    return inference_service.get_progress(db, task)


@router.post(
    "/tasks/{task_id}/infer",
    response_model=InferAccepted,
    status_code=202,
    summary="启动 AI 分析（立即返回）",
)
def start_infer(
    task_id: UUID,
    body: InferStart | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    from app.config import settings

    task = task_service.get_task_for_owner_action(db, task_id, user, lock=True)
    payload = body or InferStart(model=settings.DEFAULT_MODEL, tta=False, image_ids=None)
    batch_id, inference_ids, patches_total = inference_service.start_inference(
        db,
        task,
        model=payload.model or settings.DEFAULT_MODEL,
        tta=bool(payload.tta),
        image_ids=payload.image_ids,
    )
    # 必须先提交事务再投递 Celery，否则 worker 可能读不到 queued 行
    db.commit()
    inference_service.enqueue(str(task.id), str(batch_id))
    return InferAccepted(
        task_id=task.id, inference_ids=inference_ids, patches_total=patches_total
    )


@router.get("/tasks/{task_id}/progress", response_model=ProgressOut, summary="分析进度")
def progress(
    task_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    task = task_service.get_task_for_view(db, task_id, user)
    return _progress_of(db, task)


@router.post("/tasks/{task_id}/cancel", response_model=TaskOut, summary="取消分析")
def cancel(
    task_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    task = task_service.get_task_for_owner_action(db, task_id, user, lock=True)
    inference_service.cancel_inference(db, task)
    db.commit()
    return task_service.to_task_schema(db, task)
