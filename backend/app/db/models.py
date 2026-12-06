"""LAI-LCS v1.0 ORM：7 张表，空间版本使用 feature_id + 有效区间（对齐 01-tables.sql）。"""
from datetime import date, datetime
from uuid import UUID

from geoalchemy2 import Geometry
from sqlalchemy import (
    ARRAY, BigInteger, Boolean, CheckConstraint, Date, DateTime, Float, ForeignKey,
    Integer, SmallInteger, String, Text, UniqueConstraint, func,
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


def _uuid_pk() -> Mapped[UUID]:
    return mapped_column(PGUUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid())


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("role IN ('surveyor','reviewer','admin')", name="users_role_check"),
    )
    id: Mapped[UUID] = _uuid_pk()
    username: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(100), nullable=False)
    display_name: Mapped[str | None] = mapped_column(String(50))
    role: Mapped[str] = mapped_column(String(16), server_default="surveyor", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, server_default="true", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class Task(Base):
    __tablename__ = "tasks"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending','uploading','inferring','reviewing','done','failed')",
            name="tasks_status_check",
        ),
    )
    id: Mapped[UUID] = _uuid_pk()
    name: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(String(500))
    assignee: Mapped[str | None] = mapped_column(String(50))
    deadline: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(16), server_default="pending", nullable=False)
    owner_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    current_version: Mapped[int] = mapped_column(Integer, server_default="0", nullable=False)
    bbox: Mapped[Geometry | None] = mapped_column(Geometry(geometry_type="POLYGON", srid=4326))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class Image(Base):
    __tablename__ = "images"
    id: Mapped[UUID] = _uuid_pk()
    task_id: Mapped[UUID] = mapped_column(ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_path: Mapped[str] = mapped_column(Text, nullable=False)
    preview_path: Mapped[str | None] = mapped_column(Text)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    width: Mapped[int] = mapped_column(Integer, nullable=False)
    height: Mapped[int] = mapped_column(Integer, nullable=False)
    crs: Mapped[str] = mapped_column(String(64), nullable=False)
    resolution_m: Mapped[float | None] = mapped_column(Float)
    bbox: Mapped[Geometry] = mapped_column(Geometry(geometry_type="POLYGON", srid=4326), nullable=False)
    patches_count: Mapped[int] = mapped_column(Integer, nullable=False)
    captured_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class Inference(Base):
    __tablename__ = "inferences"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued','running','succeeded','failed','cancelled')",
            name="inferences_status_check",
        ),
    )
    id: Mapped[UUID] = _uuid_pk()
    task_id: Mapped[UUID] = mapped_column(ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False)
    image_id: Mapped[UUID] = mapped_column(ForeignKey("images.id", ondelete="CASCADE"), nullable=False)
    batch_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    status: Mapped[str] = mapped_column(String(16), server_default="queued", nullable=False)
    model: Mapped[str | None] = mapped_column(String(64))
    tta: Mapped[bool] = mapped_column(Boolean, server_default="false", nullable=False)
    patches_total: Mapped[int] = mapped_column(Integer, server_default="0", nullable=False)
    patches_done: Mapped[int] = mapped_column(Integer, server_default="0", nullable=False)
    current_patch: Mapped[int | None] = mapped_column(Integer)
    result_path: Mapped[str | None] = mapped_column(Text)
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # 契约里 inferences 没有 percent 列：进度百分比由 patches_done/patches_total 现算


class Polygon(Base):
    __tablename__ = "polygons"
    __table_args__ = (
        CheckConstraint("class_id BETWEEN 0 AND 8", name="polygons_class_id_check"),
        CheckConstraint("confidence IS NULL OR confidence BETWEEN 0 AND 1", name="polygons_confidence_check"),
        CheckConstraint("source IN ('ai','manual')", name="polygons_source_check"),
        CheckConstraint("valid_to IS NULL OR valid_to >= valid_from", name="polygons_valid_range_check"),
    )
    id: Mapped[UUID] = _uuid_pk()
    feature_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)  # 对外暴露的稳定 id
    task_id: Mapped[UUID] = mapped_column(ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False)
    class_id: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    confidence: Mapped[float | None] = mapped_column(Float)
    source: Mapped[str] = mapped_column(String(8), nullable=False)
    geometry: Mapped[Geometry] = mapped_column(Geometry(geometry_type="MULTIPOLYGON", srid=4326), nullable=False)
    valid_from: Mapped[int] = mapped_column(Integer, nullable=False)
    valid_to: Mapped[int | None] = mapped_column(Integer)
    reason: Mapped[str | None] = mapped_column(String(200))
    modified_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    modified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class Version(Base):
    __tablename__ = "versions"
    __table_args__ = (UniqueConstraint("task_id", "version", name="versions_task_id_version_key"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    task_id: Mapped[UUID] = mapped_column(ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    change_type: Mapped[str] = mapped_column(String(16), nullable=False)
    change_log: Mapped[str | None] = mapped_column(Text)
    changed_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    polygon_count: Mapped[int] = mapped_column(Integer, server_default="0", nullable=False)
    affected_ids: Mapped[list[UUID]] = mapped_column(ARRAY(PGUUID(as_uuid=True)), server_default="{}", nullable=False)


class Review(Base):
    __tablename__ = "reviews"
    __table_args__ = (
        CheckConstraint("action IN ('submit','approve','reject')", name="reviews_action_check"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    task_id: Mapped[UUID] = mapped_column(ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    action: Mapped[str] = mapped_column(String(8), nullable=False)
    comment: Mapped[str | None] = mapped_column(Text)
    reviewer_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
