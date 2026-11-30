"""initial schema — 6 张表

Revision ID: 0001
Revises:
Create Date: 2026-12-01

【负责人 D】与 backend/app/db/schema/01-tables.sql 内容一一对应;
alembic 是权威入口,start.sh 里 `alembic upgrade head` 执行。
"""
from alembic import op
import sqlalchemy as sa
from geoalchemy2 import Geometry

revision = '0001'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis;")
    op.execute("CREATE EXTENSION IF NOT EXISTS \"uuid-ossp\";")

    op.create_table(
        'users',
        sa.Column('id', sa.dialects.postgresql.UUID(), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('username', sa.String(50), unique=True, nullable=False),
        sa.Column('password_hash', sa.String(255), nullable=False),
        sa.Column('role', sa.String(20), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('NOW()')),
        sa.CheckConstraint("role IN ('surveyor','reviewer','admin')", name='check_role')
    )
    op.create_index('idx_users_username', 'users', ['username'], unique=True)

    op.create_table(
        'tasks',
        sa.Column('id', sa.dialects.postgresql.UUID(), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('name', sa.String(50), nullable=False),
        sa.Column('description', sa.Text()),
        sa.Column('owner_id', sa.dialects.postgresql.UUID(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('status', sa.String(20), server_default='pending'),
        sa.Column('deadline', sa.Date()),
        sa.Column('bbox', Geometry(geometry_type='POLYGON', srid=4326)),
        sa.Column('current_version', sa.Integer(), nullable=False, server_default='1'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('NOW()')),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('NOW()')),
        sa.CheckConstraint("status IN ('pending','uploading','inferring','reviewing','done','failed')", name='check_tasks_status')
    )
    op.create_index('idx_tasks_owner', 'tasks', ['owner_id'])
    op.create_index('idx_tasks_status', 'tasks', ['status'])
    op.create_index('idx_tasks_bbox', 'tasks', ['bbox'], postgresql_using='gist')

    op.create_table(
        'images',
        sa.Column('id', sa.dialects.postgresql.UUID(), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('task_id', sa.dialects.postgresql.UUID(), sa.ForeignKey('tasks.id', ondelete='CASCADE'), nullable=False),
        sa.Column('filename', sa.String(255), nullable=False),
        sa.Column('file_path', sa.Text(), nullable=False),
        sa.Column('width', sa.Integer(), nullable=False),
        sa.Column('height', sa.Integer(), nullable=False),
        sa.Column('file_size', sa.BigInteger()),
        sa.Column('crs', sa.String(20)),
        sa.Column('bbox', Geometry(geometry_type='POLYGON', srid=4326)),
        sa.Column('patches_count', sa.Integer(), server_default='0'),
        sa.Column('uploaded_at', sa.DateTime(timezone=True), server_default=sa.text('NOW()'))
    )
    op.create_index('idx_images_task', 'images', ['task_id'])
    op.create_index('idx_images_bbox', 'images', ['bbox'], postgresql_using='gist')

    op.create_table(
        'inferences',
        sa.Column('id', sa.dialects.postgresql.UUID(), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('image_id', sa.dialects.postgresql.UUID(), sa.ForeignKey('images.id', ondelete='CASCADE'), nullable=False),
        sa.Column('status', sa.String(20), server_default='pending'),
        sa.Column('progress', sa.Float(), server_default='0'),
        sa.Column('started_at', sa.DateTime(timezone=True)),
        sa.Column('finished_at', sa.DateTime(timezone=True)),
        sa.Column('error_message', sa.Text())
    )
    op.create_index('idx_inferences_image', 'inferences', ['image_id'])

    op.create_table(
        'polygons',
        sa.Column('id', sa.dialects.postgresql.UUID(), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('task_id', sa.dialects.postgresql.UUID(), sa.ForeignKey('tasks.id', ondelete='CASCADE'), nullable=False),
        sa.Column('version', sa.Integer(), nullable=False, server_default='1'),
        sa.Column('class_id', sa.Integer(), nullable=False),
        sa.Column('confidence', sa.Float()),
        sa.Column('geometry', Geometry(geometry_type='MULTIPOLYGON', srid=4326), nullable=False),
        sa.Column('source', sa.String(20), server_default='ai'),
        sa.Column('modified_by', sa.dialects.postgresql.UUID(), sa.ForeignKey('users.id')),
        sa.Column('modified_at', sa.DateTime(timezone=True), server_default=sa.text('NOW()')),
        sa.Column('is_deleted', sa.Boolean(), server_default=sa.text('FALSE')),
        sa.CheckConstraint('class_id BETWEEN 0 AND 8', name='check_polygons_class_id'),
        sa.CheckConstraint("source IN ('ai','manual')", name='check_polygons_source')
    )
    op.create_index('idx_polygons_task_version', 'polygons', ['task_id', 'version'])
    op.create_index('idx_polygons_geom', 'polygons', ['geometry'], postgresql_using='gist')
    op.create_index('idx_polygons_class', 'polygons', ['class_id'])

    op.create_table(
        'versions',
        sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column('task_id', sa.dialects.postgresql.UUID(), sa.ForeignKey('tasks.id', ondelete='CASCADE'), nullable=False),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.Column('change_type', sa.String(20)),
        sa.Column('changed_by', sa.dialects.postgresql.UUID(), sa.ForeignKey('users.id')),
        sa.Column('change_log', sa.Text()),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('NOW()')),
        sa.UniqueConstraint('task_id', 'version', name='uq_versions_task_version')
    )
    op.create_index('idx_versions_task', 'versions', ['task_id'])

    # ---- 种子用户(没有它,首次部署后 users 表为空,任何人都无法登录) ----
    # 用 pgcrypto 的 crypt() 在库内生成 bcrypt 哈希($2a$ 格式,passlib 可直接校验),
    # 避免"迁移里写死哈希/依赖 Python bcrypt"两种方案的环境问题。
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")
    op.execute(
        "INSERT INTO users (username, password_hash, role) "
        "VALUES ('admin', crypt('admin123', gen_salt('bf', 12)), 'admin') "
        "ON CONFLICT (username) DO NOTHING"
    )


def downgrade() -> None:
    op.drop_index('idx_versions_task', table_name='versions')
    op.drop_table('versions')
    op.drop_index('idx_polygons_task_version', table_name='polygons')
    op.drop_index('idx_polygons_class', table_name='polygons')
    op.drop_index('idx_polygons_geom', table_name='polygons')
    op.drop_table('polygons')
    op.drop_index('idx_inferences_image', table_name='inferences')
    op.drop_table('inferences')
    op.drop_index('idx_images_task', table_name='images')
    op.drop_index('idx_images_bbox', table_name='images')
    op.drop_table('images')
    op.drop_index('idx_tasks_bbox', table_name='tasks')
    op.drop_index('idx_tasks_status', table_name='tasks')
    op.drop_index('idx_tasks_owner', table_name='tasks')
    op.drop_table('tasks')
    op.drop_index('idx_users_username', table_name='users')
    op.drop_table('users')
