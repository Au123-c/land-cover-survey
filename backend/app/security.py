"""密码哈希与 JWT（契约 §4.1）。"""
from datetime import datetime, timedelta, timezone
from typing import Literal
from uuid import UUID

from jose import JWTError, jwt
from passlib.context import CryptContext

from app.config import settings
from app.errors import auth_token_invalid

# bcrypt rounds=12：与 docs/00-backend-guide.md §4.1 一致
pwd_context = CryptContext(schemes=["bcrypt"], bcrypt__rounds=12, deprecated="auto")


def hash_password(plain: str) -> str:
    return pwd_context.hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return pwd_context.verify(plain, hashed)
    except ValueError:
        # 哈希串损坏/算法不认识，按验证失败处理，不要 500
        return False


def create_token(user_id: str | UUID, role: str, kind: Literal["access", "refresh"]) -> str:
    now = datetime.now(timezone.utc)
    delta = (
        timedelta(hours=settings.ACCESS_TOKEN_HOURS)
        if kind == "access"
        else timedelta(days=settings.REFRESH_TOKEN_DAYS)
    )
    payload = {
        "sub": str(user_id),
        "role": role,
        "type": kind,
        "iat": int(now.timestamp()),
        "exp": int((now + delta).timestamp()),
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def decode_token(token: str, expected_type: Literal["access", "refresh"] = "access") -> dict:
    try:
        payload = jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
    except JWTError:
        raise auth_token_invalid()
    if payload.get("type") != expected_type:
        raise auth_token_invalid()
    if not payload.get("sub"):
        raise auth_token_invalid()
    return payload


def access_expires_in() -> int:
    """契约 §4.1 的 expires_in，单位秒。"""
    return settings.ACCESS_TOKEN_HOURS * 3600
