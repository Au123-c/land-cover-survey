"""FastAPI 依赖：数据库会话、当前用户、角色校验（契约 §4.1）。"""
from collections.abc import Generator
from uuid import UUID

from fastapi import Depends, Header
from sqlalchemy.orm import Session

from app.db.database import SessionLocal
from app.db.models import User
from app.errors import auth_token_invalid, forbidden
from app.security import decode_token


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def get_current_user(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> User:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise auth_token_invalid("请先登录")
    token = authorization.split(" ", 1)[1].strip()
    payload = decode_token(token, expected_type="access")
    try:
        user_id = UUID(payload["sub"])
    except (KeyError, ValueError):
        raise auth_token_invalid()
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise auth_token_invalid()
    return user


def require_roles(*roles: str):
    def _dep(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise forbidden()
        return user

    return _dep
