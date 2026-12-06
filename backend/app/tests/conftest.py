"""pytest 公共夹具。

测试库：由环境变量 DATABASE_URL 指定（CI/容器里指向测试库）。
会话开始时重建 schema（01-tables.sql + 02-procedures.sql），每个用例前清表。
构造数据的工具函数在 app/tests/helpers.py，用例通过 `from app.tests.helpers import ...` 使用。
"""
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.tests.helpers import SQUARE, make_tif, make_task, make_user, upload_image, force_status  # noqa: F401

SQL_DIR = Path(__file__).resolve().parents[1] / "db"
SCHEMA_SQL = SQL_DIR / "schema" / "01-tables.sql"
PROC_SQL = SQL_DIR / "init" / "02-procedures.sql"

RESET_SQL = """
DROP TABLE IF EXISTS reviews, versions, polygons, inferences, images, tasks, users CASCADE;
DROP FUNCTION IF EXISTS sp_commit_version(uuid, int, text, text, uuid, jsonb) CASCADE;
DROP FUNCTION IF EXISTS sp_restore_version(uuid, int, int, uuid, text) CASCADE;
DROP FUNCTION IF EXISTS sp_recalc_task_stats(uuid, int, geometry, uuid[]) CASCADE;
DROP FUNCTION IF EXISTS fn_area_m2(geometry) CASCADE;
"""


def _exec_file(conn, path: Path) -> None:
    """整份执行 SQL 文件。

    不能用 exec_driver_sql：存储过程体里有 `%`（psycopg2 会把 % 当占位符，
    而 SQLAlchemy 传的是 immutabledict，报 "is not a sequence"）。
    走原始 DBAPI 游标、不传参数即可。
    """
    raw = conn.connection.dbapi_connection
    with raw.cursor() as cur:
        cur.execute(path.read_text(encoding="utf-8"))


@pytest.fixture(scope="session", autouse=True)
def _prepare_schema():
    from app.db.database import engine
    from app.db.seed import seed_users

    with engine.begin() as conn:
        conn.exec_driver_sql(RESET_SQL)
        _exec_file(conn, SCHEMA_SQL)
        _exec_file(conn, PROC_SQL)
        # 重建表会把迁移灌的种子账号一起删掉，测试库留在库里方便人工验收时重新补上
        seed_users(conn)
    yield


@pytest.fixture(autouse=True)
def _clean_tables():
    from app.db.database import engine

    with engine.begin() as conn:
        conn.execute(
            text(
                "TRUNCATE reviews, versions, polygons, inferences, images, tasks"
                " RESTART IDENTITY CASCADE"
            )
        )
    yield


@pytest.fixture()
def client():
    from app.main import app

    with TestClient(app) as c:
        yield c


@pytest.fixture()
def db():
    from app.db.database import SessionLocal

    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def admin_headers():
    return {"Authorization": f"Bearer {make_user('admin', 'admin_test')}"}


@pytest.fixture()
def surveyor_headers():
    return {"Authorization": f"Bearer {make_user('surveyor', 'surveyor_test')}"}


@pytest.fixture()
def reviewer_headers():
    return {"Authorization": f"Bearer {make_user('reviewer', 'reviewer_test')}"}


@pytest.fixture()
def other_surveyor_headers():
    return {"Authorization": f"Bearer {make_user('surveyor', 'surveyor_other')}"}


@pytest.fixture(scope="session")
def tif_path(tmp_path_factory):
    return make_tif(tmp_path_factory.mktemp("imgs") / "demo.tif")
