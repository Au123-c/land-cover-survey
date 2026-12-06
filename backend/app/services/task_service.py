"""任务与审核业务（契约 5–11）。

任务级权限只在这里定义一次，其它模块（多边形、统计、导出、推理）必须复用。
"""
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import Image, Review, Task, User
from app.errors import (
    AppError,
    forbidden,
    not_found,
    state_invalid,
    task_name_duplicated,
    validation_error,
)
from app.schemas import (
    ReviewRecordOut,
    TaskCreate,
    TaskOut,
    TaskPatch,
    UserBrief,
)
from app.task_state import ensure_action, transition

# ---------------------------------------------------------------- 权限


def _fetch(db: Session, task_id: UUID, lock: bool = False) -> Task:
    stmt = select(Task).where(Task.id == task_id)
    if lock:
        stmt = stmt.with_for_update()
    task = db.execute(stmt).scalar_one_or_none()
    if task is None:
        raise not_found("任务")
    return task


def get_task_for_view(db: Session, task_id: UUID, user: User) -> Task:
    """看：surveyor 只能看自己的任务，看别人的返回 404（不暴露该任务存在）。"""
    task = _fetch(db, task_id)
    if user.role == "surveyor" and task.owner_id != user.id:
        raise not_found("任务")
    return task


def get_task_for_edit(db: Session, task_id: UUID, user: User, lock: bool = False) -> Task:
    """改多边形：先按"看"的规则校验，再要求 owner 或 reviewer/admin。"""
    task = _fetch(db, task_id, lock=lock)
    if user.role == "surveyor" and task.owner_id != user.id:
        raise not_found("任务")
    if user.role not in ("reviewer", "admin") and task.owner_id != user.id:
        raise forbidden()
    return task


def get_task_for_owner_action(db: Session, task_id: UUID, user: User, lock: bool = False) -> Task:
    """上传、推理、提交审核、删除：要求 owner 或 admin。"""
    task = _fetch(db, task_id, lock=lock)
    if user.role != "admin" and task.owner_id != user.id:
        if user.role == "surveyor":
            raise not_found("任务")
        raise forbidden()
    return task


# ---------------------------------------------------------------- 展示用转换


def _bbox_of(db: Session, task: Task) -> list[float] | None:
    if task.bbox is None:
        return None
    row = db.execute(
        select(
            func.ST_XMin(Task.bbox),
            func.ST_YMin(Task.bbox),
            func.ST_XMax(Task.bbox),
            func.ST_YMax(Task.bbox),
        ).where(Task.id == task.id)
    ).one()
    return [float(row[0]), float(row[1]), float(row[2]), float(row[3])]


def _last_review(db: Session, task_id: UUID) -> ReviewRecordOut | None:
    row = db.execute(
        select(Review, User)
        .join(User, User.id == Review.reviewer_id)
        .where(Review.task_id == task_id)
        .order_by(Review.created_at.desc(), Review.id.desc())
        .limit(1)
    ).first()
    if row is None:
        return None
    review, user = row
    return ReviewRecordOut(
        action=review.action,
        comment=review.comment,
        by=UserBrief(id=user.id, username=user.username),
        at=review.created_at,
    )


def to_task_schema(db: Session, task: Task) -> TaskOut:
    owner = db.get(User, task.owner_id)
    image_count = db.execute(
        select(func.count()).select_from(Image).where(Image.task_id == task.id)
    ).scalar_one()
    return TaskOut(
        id=task.id,
        name=task.name,
        description=task.description,
        assignee=task.assignee,
        deadline=task.deadline,
        status=task.status,
        owner=UserBrief(id=owner.id, username=owner.username),
        current_version=task.current_version,
        image_count=int(image_count),
        bbox=_bbox_of(db, task),
        last_review=_last_review(db, task.id),
        created_at=task.created_at,
        updated_at=task.updated_at,
    )


# ---------------------------------------------------------------- CRUD


def create_task(db: Session, user: User, body: TaskCreate) -> Task:
    name = body.name.strip()
    if not name:
        raise validation_error("任务名称不能为空", [{"field": "name", "message": "不能为空"}])
    task = Task(
        name=name,
        description=body.description,
        assignee=body.assignee,
        deadline=body.deadline,
        owner_id=user.id,
        status="pending",
        current_version=0,
    )
    db.add(task)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise task_name_duplicated()
    return task


def list_tasks(
    db: Session,
    user: User,
    *,
    page: int = 1,
    page_size: int = 20,
    status: str | None = None,
    keyword: str | None = None,
    mine: bool = False,
    sort: str = "created_at_desc",
) -> tuple[list[Task], int]:
    stmt = select(Task)
    if user.role == "surveyor" or mine:
        stmt = stmt.where(Task.owner_id == user.id)
    if status:
        wanted = [s.strip() for s in status.split(",") if s.strip()]
        stmt = stmt.where(Task.status.in_(wanted))
    if keyword:
        stmt = stmt.where(Task.name.ilike(f"%{keyword}%"))

    if sort == "deadline_asc":
        stmt = stmt.order_by(Task.deadline.asc().nullslast(), Task.created_at.desc())
    else:
        stmt = stmt.order_by(Task.created_at.desc(), Task.id.desc())

    total = db.execute(
        select(func.count()).select_from(stmt.subquery())
    ).scalar_one()
    items = db.execute(
        stmt.offset((page - 1) * page_size).limit(page_size)
    ).scalars().all()
    return list(items), int(total)


def patch_task(db: Session, task: Task, body: TaskPatch) -> Task:
    ensure_action(task, "patch_task")
    data = body.model_dump(exclude_unset=True)
    if not data:
        return task
    if "name" in data:
        name = (data.pop("name") or "").strip()
        if not name:
            raise validation_error("任务名称不能为空", [{"field": "name", "message": "不能为空"}])
        task.name = name
    for field in ("description", "assignee", "deadline"):
        if field in data:
            setattr(task, field, data.pop(field))
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise task_name_duplicated()
    return task


def delete_task(db: Session, task: Task) -> None:
    ensure_action(task, "delete_task")
    db.delete(task)
    db.flush()


# ---------------------------------------------------------------- 审核


def submit_task(db: Session, task: Task, user: User, comment: str | None) -> Task:
    ensure_action(task, "review")
    if task.owner_id != user.id and user.role != "admin":
        raise forbidden("只有任务负责人可以提交审核")
    db.add(
        Review(
            task_id=task.id,
            version=task.current_version,     # 审核不改版本号
            action="submit",
            comment=comment,
            reviewer_id=user.id,
        )
    )
    db.flush()
    return task


def review_task(db: Session, task: Task, user: User, action: str, comment: str | None) -> Task:
    if user.role not in ("reviewer", "admin"):
        raise forbidden("只有审核员或管理员可以审核")
    ensure_action(task, "review")
    if action not in ("approve", "reject"):
        raise validation_error("action 只能是 approve 或 reject")
    if action == "reject" and not (comment or "").strip():
        raise validation_error(
            "驳回必须填写意见", [{"field": "comment", "message": "驳回时必填"}]
        )
    db.add(
        Review(
            task_id=task.id,
            version=task.current_version,
            action=action,
            comment=comment,
            reviewer_id=user.id,
        )
    )
    if action == "approve":
        transition(task, "done")
    db.flush()
    return task


def ensure_state(task: Task, action: str) -> None:
    """给其它模块用的转发，避免它们直接 import task_state 时漏掉状态码细节。"""
    try:
        ensure_action(task, action)
    except AppError:
        raise
    except KeyError:
        raise state_invalid(task.status)
