"""v1.0 基线：7 表 + 存储过程 + 种子账号。

重建为全组确认的 v1.0 结构（旧课设骨架的表结构不兼容，仅含实验数据）。
SQL 以 `db/schema/01-tables.sql` 与 `db/init/02-procedures.sql` 为唯一来源，
`start.sh` 里直接用 psql 灌的就是这两份文件，所以两个入口必须等价。
"""
from pathlib import Path

from alembic import op

revision = "0002_v1_baseline"
down_revision = "0001_initial"

_APP_DIR = Path(__file__).resolve().parents[2]          # backend/app
_TABLES_SQL = _APP_DIR / "db" / "schema" / "01-tables.sql"
_PROCEDURES_SQL = _APP_DIR / "db" / "init" / "02-procedures.sql"

# 旧骨架里的存储过程签名，重建时必须先删掉，否则同名不同参会留下两个版本
_DROP_FUNCS = (
    "DROP FUNCTION IF EXISTS sp_commit_version(uuid,text,text,uuid,jsonb) CASCADE",
    "DROP FUNCTION IF EXISTS sp_recalc_task_stats(uuid,int) CASCADE",
    "DROP FUNCTION IF EXISTS fn_area_m2(geometry) CASCADE",
)

_SEED_USERS = (
    ("admin", "admin123", "管理员", "admin"),
    ("surveyor1", "123456", "调查员1", "surveyor"),
    ("reviewer1", "123456", "审核员1", "reviewer"),
)


def _run_sql_file(path: Path) -> None:
    """整份文件一次执行：文件里有 $$ ... $$ 包裹的函数体，不能按分号切分。

    走原始 DBAPI 游标而不是 exec_driver_sql：函数体里有 `%`
    （psycopg2 会当占位符，SQLAlchemy 传 immutabledict → TypeError）。
    """
    if not path.exists():
        raise FileNotFoundError(f"缺少 SQL 文件：{path}")
    bind = op.get_bind()
    raw = bind.connection.dbapi_connection
    with raw.cursor() as cur:
        cur.execute(path.read_text(encoding="utf-8"))


def upgrade() -> None:
    op.execute("DROP TABLE IF EXISTS reviews,versions,polygons,inferences,images,tasks,users CASCADE")
    for stmt in _DROP_FUNCS:
        op.execute(stmt)

    _run_sql_file(_TABLES_SQL)
    _run_sql_file(_PROCEDURES_SQL)

    from passlib.context import CryptContext
    pwd = CryptContext(schemes=["bcrypt"], bcrypt__rounds=12)
    for username, plain, display_name, role in _SEED_USERS:
        op.execute(
            "INSERT INTO users (username, password_hash, display_name, role) VALUES (%s, %s, %s, %s)"
            " ON CONFLICT (username) DO NOTHING",
            (username, pwd.hash(plain), display_name, role),
        )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS reviews,versions,polygons,inferences,images,tasks,users CASCADE")
    for stmt in _DROP_FUNCS:
        op.execute(stmt)
