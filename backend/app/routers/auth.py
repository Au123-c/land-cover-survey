"""认证（契约 1–4）。"""
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import User
from app.deps import get_current_user, get_db
from app.errors import AppError, username_taken, validation_error
from app.schemas import LoginIn, RefreshIn, RegisterIn, TokenOut, UserOut
from app.security import (
    access_expires_in,
    create_token,
    decode_token,
    hash_password,
    verify_password,
)

router = APIRouter(prefix="/auth", tags=["auth"])


def _token_out(user: User) -> TokenOut:
    return TokenOut(
        access_token=create_token(user.id, user.role, "access"),
        refresh_token=create_token(user.id, user.role, "refresh"),
        token_type="bearer",
        expires_in=access_expires_in(),
        user=UserOut.model_validate(user),
    )


@router.post("/login", response_model=TokenOut, summary="登录")
def login(body: LoginIn, db: Session = Depends(get_db)):
    user = db.execute(select(User).where(User.username == body.username)).scalar_one_or_none()
    if user is None or not verify_password(body.password, user.password_hash):
        # 用户名不存在与密码错误必须给同样的错误，避免用户名枚举
        raise AppError(401, "AUTH_INVALID_CREDENTIALS", "用户名或密码错误")
    if not user.is_active:
        raise AppError(401, "AUTH_INVALID_CREDENTIALS", "账号已停用")
    return _token_out(user)


@router.post("/refresh", response_model=TokenOut, summary="刷新令牌")
def refresh(body: RefreshIn, db: Session = Depends(get_db)):
    from uuid import UUID

    payload = decode_token(body.refresh_token, expected_type="refresh")
    user = db.get(User, UUID(str(payload["sub"])))
    if user is None or not user.is_active:
        raise AppError(401, "AUTH_TOKEN_INVALID", "令牌无效或已过期")
    return _token_out(user)


@router.get("/me", response_model=UserOut, summary="当前用户")
def me(user: User = Depends(get_current_user)):
    return UserOut.model_validate(user)


@router.post("/register", response_model=UserOut, status_code=201, summary="注册")
def register(body: RegisterIn, db: Session = Depends(get_db)):
    username = body.username.strip()
    if not username:
        raise validation_error("用户名不能为空", [{"field": "username", "message": "不能为空"}])
    user = User(
        username=username,
        password_hash=hash_password(body.password),
        display_name=body.display_name,
        role="surveyor",          # 注册一律 surveyor，role 不可自选
        is_active=True,
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise username_taken()
    return UserOut.model_validate(user)
