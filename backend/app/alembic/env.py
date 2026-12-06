"""Alembic env(负责人 D)。同步引擎跑迁移(alembic 不支持 asyncpg 直连)。"""
from logging.config import fileConfig
import os

from sqlalchemy import engine_from_config, pool
from alembic import context

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# 用环境变量覆盖 URL,避免 .env 与 alembic.ini 不一致
db_url = "postgresql+psycopg2://{user}:{pwd}@{host}:{port}/{db}".format(
    user=os.getenv("DB_USER", "lailcs"),
    pwd=os.getenv("DB_PASSWORD", "changeme"),
    host=os.getenv("DB_HOST", "db"),
    port=os.getenv("DB_PORT", "5432"),
    db=os.getenv("DB_NAME", "lailcs"),
)
config.set_main_option("sqlalchemy.url", db_url)

from app.db.models import Base

# 目前迁移全部手写（DDL 以 db/schema/01-tables.sql 为唯一源），target_metadata 只给
# 后续 `alembic revision --autogenerate` 用，不影响现有 upgrade 流程。
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=db_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
