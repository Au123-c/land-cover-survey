"""全组唯一类型源(Pydantic v2)。

填空规则:所有路由/服务的入参和返回值,只能 import 本文件的模型,禁止自己再定义。
字段与 docs/00-api-contract.md 一一对应;改字段 = 改契约 = 组长批准。
"""
from datetime import date, datetime
from typing import Literal, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

Role = Literal["surveyor", "reviewer", "admin"]
TaskStatus = Literal["pending", "uploading", "inferring", "reviewing", "done", "failed"]


# ---------- 认证 ----------
class LoginIn(BaseModel):
    username: str
    password: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    username: str
    role: Role


class TokenOut(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    user: UserOut


class RegisterIn(BaseModel):
    username: str = Field(max_length=50)
    password: str = Field(min_length=8)
    role: Role = "surveyor"


# ---------- 任务 ----------
class TaskCreate(BaseModel):
    name: str = Field(max_length=50)
    description: Optional[str] = None
    deadline: Optional[date] = None


class TaskPatch(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    deadline: Optional[date] = None


class TaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    name: str
    description: Optional[str]
    owner_id: UUID
    status: TaskStatus
    deadline: Optional[date]
    current_version: int
    created_at: datetime
    updated_at: datetime


class PageOut(BaseModel):
    """所有列表接口统一分页包。"""
    items: list
    total: int
    page: int
    size: int


# ---------- 影像 ----------
class ImageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    task_id: UUID
    filename: str
    width: int
    height: int
    file_size: Optional[int]
    crs: Optional[str]
    patches_count: int
    uploaded_at: datetime


# ---------- 推理 ----------
class InferStart(BaseModel):
    """空 body 占位,保留扩展位。"""

class InferAccepted(BaseModel):
    inference_id: UUID
    status: Literal["pending"] = "pending"


class FeatureItem(BaseModel):
    """矢量化输出单条(B 产出,格式见 docs/00-handoff-formats.md §1/§2)。
    class_id 已是 SQL 编码 1..7(+1 偏移在 vectorize_service 完成)。"""
    class_id: int = Field(ge=1, le=7)
    confidence: Optional[float] = None
    source: Literal["ai", "manual"] = "ai"
    geometry: dict  # GeoJSON MultiPolygon,坐标已 EPSG:4326


class InferDonePayload(BaseModel):
    """B→A 内部回调 POST /internal/infer/{id}/done 的 body。"""
    features: list[FeatureItem]


class ProgressOut(BaseModel):
    status: Literal["pending", "running", "succeeded", "failed", "cancelled"]
    progress: float = Field(ge=0, le=1)
    patches_done: int
    patches_total: int


# ---------- 多边形 ----------
class PolygonCreate(BaseModel):
    # 人工可创建类别仅 1..7:0=忽略不写库,8=vehicle 课设不产出(前端弹窗已灰禁)
    class_id: int = Field(ge=1, le=7)
    geometry: dict  # GeoJSON Polygon 或 MultiPolygon,入库统一转 MultiPolygon(EPSG:4326)


class PolygonPatch(BaseModel):
    class_id: Optional[int] = Field(default=None, ge=1, le=7)
    geometry: Optional[dict] = None


class PolygonProps(BaseModel):
    """GeoJSON feature.properties 的固定结构(C 渲染属性卡按此取值)。"""
    id: UUID
    class_id: int
    confidence: Optional[float]
    source: Literal["ai", "manual"]
    modified_by: Optional[UUID]
    area_m2: Optional[float] = None


# ---------- 版本 ----------
class VersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    version: int
    change_type: Optional[str]
    changed_by: Optional[UUID]
    change_log: Optional[str]
    created_at: datetime


# ---------- 统计 ----------
class StatsRow(BaseModel):
    class_id: int
    class_name: str
    polygon_count: int
    area_m2: float
    area_mu: float
