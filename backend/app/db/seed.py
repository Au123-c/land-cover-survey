"""演示/开发种子账号（唯一来源）。

三处共用这份定义，避免"迁移灌进去的账号"和"脚本重灌的账号"不一致：
  - `app/alembic/versions/0002_v1_baseline.py`：建表后灌种子
  - `app/tests/conftest.py`：pytest 会 DROP 全部表重建，重建后补回种子
  - `scripts/seed_users.py`：手工往已有库补种子（幂等）

账号与课设说明一致：admin/admin123、surveyor1/123456、reviewer1/123456。
"""
from __future__ import annotations

from sqlalchemy import text

SEED_USERS: tuple[tuple[str, str, str, str], ...] = (
    # (username, password, display_name, role)
    ("admin", "admin123", "管理员", "admin"),
    ("surveyor1", "123456", "调查员1", "surveyor"),
    ("reviewer1", "123456", "审核员1", "reviewer"),
)

_INSERT_SQL = text(
    "INSERT INTO users (username, password_hash, display_name, role)"
    " VALUES (:username, :password_hash, :display_name, :role)"
    " ON CONFLICT (username) DO NOTHING"
)


def seed_users(bind) -> list[str]:
    """把种子账号写进库（已存在的跳过），返回本次实际插入的用户名。

    `bind` 可以是 Connection / Session；bcrypt 只在真的需要插入时才计算，
    重复调用不会重新哈希，也不会改已存在账号的密码。
    """
    from app.security import hash_password

    inserted: list[str] = []
    for username, password, display_name, role in SEED_USERS:
        exists = bind.execute(
            text("SELECT 1 FROM users WHERE username = :u"), {"u": username}
        ).first()
        if exists:
            continue
        bind.execute(
            _INSERT_SQL,
            {
                "username": username,
                "password_hash": hash_password(password),
                "display_name": display_name,
                "role": role,
            },
        )
        inserted.append(username)
    return inserted
