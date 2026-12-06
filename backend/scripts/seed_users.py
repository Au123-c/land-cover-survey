"""往当前库补种子账号（幂等）。

pytest 会 DROP 全部表重建，迁移灌的 admin/surveyor1/reviewer1 会一起消失；
跑完测试后要做人工验收（登录、导出、前端联调）时执行这个脚本把账号补回来：

    docker run --rm --network lailcs_default -v $PWD/backend:/app -w /app \
      -e DATABASE_URL="postgresql+psycopg2://lailcs:changeme@db:5432/lailcs" \
      -e PYTHONPATH=/app lailcs-backend:dev python scripts/seed_users.py
"""
from __future__ import annotations

import sys

from sqlalchemy import select, text

from app.db.database import engine
from app.db.seed import SEED_USERS, seed_users


def main() -> int:
    with engine.begin() as conn:
        inserted = seed_users(conn)

    with engine.connect() as conn:
        rows = conn.execute(
            text("SELECT username, role FROM users ORDER BY username")
        ).all()

    print("种子账号定义：")
    for username, password, display_name, role in SEED_USERS:
        print(f"  {username:10s} / {password:8s}  {display_name}  [{role}]")
    print(f"本次新插入：{inserted or '无（已存在）'}")
    print("当前库内账号：")
    for username, role in rows:
        print(f"  {username:20s} {role}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
