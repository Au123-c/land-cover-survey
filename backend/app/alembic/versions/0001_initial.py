"""0001 baseline — 只建扩展，真正的表结构在 0002_v1_baseline

Revision ID: 0001
Revises:
Create Date: 2026-12-01

历史说明：本文件原先按旧契约（6 张表、feature_id 作多边形主键）建表，该结构已废弃。
v1.0 的表结构统一由 0002_v1_baseline 创建（它会先 DROP 再整份执行
`app/db/schema/01-tables.sql`），所以这里只保留扩展创建，作为可回退的基线。

保留 revision 标识 `0001` 是为了让已经 stamp 过 0001 的库仍能正常 `upgrade head`。
"""
from alembic import op

revision = '0001'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis;")
    # 种子用户密码用 bcrypt（pgcrypto 提供 crypt/gen_salt 的备选路径），
    # 迁移里实际用 passlib 生成哈希，但保留扩展以方便 SQL 侧手工造密码。
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto;")


def downgrade() -> None:
    op.execute("DROP EXTENSION IF EXISTS pgcrypto;")
    op.execute("DROP EXTENSION IF EXISTS postgis;")
