"""用户管理（契约 31–32，仅 admin）。"""
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import User
from app.deps import get_db, require_roles
from app.errors import not_found, validation_error
from app.schemas import Page, UserOut, UserPatch

router = APIRouter(prefix="/users", tags=["users"])


@router.get("", response_model=Page[UserOut], summary="用户列表")
def list_users(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    keyword: str | None = Query(None, max_length=50),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin")),
):
    stmt = select(User)
    if keyword:
        stmt = stmt.where(User.username.ilike(f"%{keyword}%"))
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    rows = db.execute(
        stmt.order_by(User.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    ).scalars()
    return Page[UserOut](
        items=[UserOut.model_validate(r) for r in rows],
        total=int(total),
        page=page,
        page_size=page_size,
    )


@router.patch("/{user_id}", response_model=UserOut, summary="修改用户角色/启用状态")
def patch_user(
    user_id: UUID,
    body: UserPatch,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin")),
):
    target = db.get(User, user_id)
    if target is None:
        raise not_found("用户")
    data = body.model_dump(exclude_unset=True)
    if "is_active" in data and data["is_active"] is False and target.id == user.id:
        raise validation_error("不能停用自己的账号", [{"field": "is_active", "message": "不能停用自己"}])
    if "role" in data and data["role"] is not None:
        if data["role"] not in ("surveyor", "reviewer", "admin"):
            raise validation_error("role 只能是 surveyor、reviewer 或 admin")
        target.role = data["role"]
    if "is_active" in data and data["is_active"] is not None:
        target.is_active = bool(data["is_active"])
    db.commit()
    return UserOut.model_validate(target)
