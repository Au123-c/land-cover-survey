"""同步 SQLAlchemy 引擎（psycopg2），FastAPI 与 Celery worker 共用。"""
from collections.abc import Generator
from contextlib import contextmanager

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings

engine = create_engine(
    settings.DATABASE_URL,
    pool_size=10,
    max_overflow=20,
    pool_pre_ping=True,
    future=True,
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)


def get_session() -> Generator[Session, None, None]:
    """路由里用的裸会话（不自动提交）。一般直接用 deps.get_db。"""
    with SessionLocal() as session:
        yield session


@contextmanager
def sync_session() -> Generator[Session, None, None]:
    """给 Celery worker / 脚本使用：成功提交，异常回滚。"""
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
