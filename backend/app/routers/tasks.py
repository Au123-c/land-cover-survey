"""任务与审核（契约 5–11）。"""
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.config import settings
from app.db.models import User
from app.deps import get_current_user, get_db
from app.schemas import (
    Page,
    ReviewIn,
    SubmitIn,
    TaskCreate,
    TaskOut,
    TaskPatch,
)
from app.services import task_service

router = APIRouter(prefix="/tasks", tags=["tasks"])


@router.get("", response_model=Page[TaskOut], summary="任务列表")
def list_tasks(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status_: str | None = Query(None, alias="status"),
    keyword: str | None = Query(None, max_length=50),
    mine: bool = Query(False),
    sort: str = Query("created_at_desc", pattern="^(created_at_desc|deadline_asc)$"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    items, total = task_service.list_tasks(
        db,
        user,
        page=page,
        page_size=page_size,
        status=status_,
        keyword=keyword,
        mine=mine,
        sort=sort,
    )
    return Page[TaskOut](
        items=[task_service.to_task_schema(db, t) for t in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("", response_model=TaskOut, status_code=201, summary="创建任务")
def create_task(
    body: TaskCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    task = task_service.create_task(db, user, body)
    db.commit()
    return task_service.to_task_schema(db, task)


@router.get("/{task_id}", response_model=TaskOut, summary="任务详情")
def get_task(
    task_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    task = task_service.get_task_for_view(db, task_id, user)
    return task_service.to_task_schema(db, task)


@router.patch("/{task_id}", response_model=TaskOut, summary="修改任务")
def patch_task(
    task_id: UUID,
    body: TaskPatch,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    task = task_service.get_task_for_owner_action(db, task_id, user, lock=True)
    task_service.patch_task(db, task, body)
    db.commit()
    return task_service.to_task_schema(db, task)


@router.delete("/{task_id}", status_code=204, summary="删除任务")
def delete_task(
    task_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    task = task_service.get_task_for_owner_action(db, task_id, user, lock=True)
    task_service.delete_task(db, task)
    db.commit()
    # 事务提交后再删文件，避免回滚后文件已丢
    for base in (settings.UPLOAD_DIR, settings.PREVIEW_DIR):
        Path(base, str(task_id)).exists() and _rmtree(Path(base, str(task_id)))
    return Response(status_code=204)


def _rmtree(path: Path) -> None:
    import shutil

    shutil.rmtree(path, ignore_errors=True)


@router.post("/{task_id}/submit", response_model=TaskOut, summary="提交审核")
def submit(
    task_id: UUID,
    body: SubmitIn | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    task = task_service.get_task_for_view(db, task_id, user)
    task_service.submit_task(db, task, user, (body.comment if body else None))
    db.commit()
    return task_service.to_task_schema(db, task)


@router.post("/{task_id}/review", response_model=TaskOut, summary="审核")
def review(
    task_id: UUID,
    body: ReviewIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    task = task_service.get_task_for_view(db, task_id, user)
    task_service.review_task(db, task, user, body.action, body.comment)
    db.commit()
    return task_service.to_task_schema(db, task)

