"""对外数据契约（契约 §3）。前端 `frontend/src/api/types.ts` 必须与这里逐字对应。

字段名全部 snake_case；可空字段一律用 `| None`，不要用空字符串代替 null。
"""
from datetime import date, datetime
from typing import Annotated, Generic, Literal, TypeVar
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

T = TypeVar("T")

BBox = Annotated[list[float], Field(min_length=4, max_length=4)]   # [minx,miny,maxx,maxy]


def _to_bbox(value):
    """把 ORM 里的 PostGIS 几何（WKBElement / WKT / EWKT）统一转成 [minx,miny,maxx,maxy]。"""
    if value is None:
        return None
    if isinstance(value, (list, tuple)):
        return list(value)
    if isinstance(value, dict):                     # 已经是 {"min_lon": ...} 之类
        return [
            value.get("min_lon", value.get("minx")),
            value.get("min_lat", value.get("miny")),
            value.get("max_lon", value.get("maxx")),
            value.get("max_lat", value.get("maxy")),
        ]
    from shapely import wkb, wkt

    raw = value
    if isinstance(raw, memoryview):
        raw = raw.tobytes()
    if isinstance(raw, (bytes, bytearray)):
        geom = wkb.loads(bytes(raw))
    else:
        text = str(raw).strip()
        if text.upper().startswith("SRID="):        # EWKT：SRID=4326;POLYGON((...))
            text = text.split(";", 1)[1]
        if text and len(text) >= 18 and len(text) % 2 == 0 and all(
            c in "0123456789abcdefABCDEF" for c in text
        ):
            # psycopg2 对 geometry 列默认返回十六进制 EWKB 文本
            geom = wkb.loads(bytes.fromhex(text))
        else:
            geom = wkt.loads(text)
    minx, miny, maxx, maxy = geom.bounds
    return [minx, miny, maxx, maxy]

TaskStatus = Literal["pending", "uploading", "inferring", "reviewing", "done", "failed"]
InferenceStatus = Literal["queued", "running", "succeeded", "failed", "cancelled"]
ChangeType = Literal[
    "ai_infer", "create", "update", "delete", "restore", "submit", "approve", "reject"
]
Role = Literal["surveyor", "reviewer", "admin"]


class ORMBase(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------------------------------------------------------------- 通用
class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int


class UserBrief(BaseModel):
    id: UUID
    username: str


# ---------------------------------------------------------------- 用户
class RegisterIn(BaseModel):
    username: str = Field(min_length=3, max_length=32, pattern=r"^[A-Za-z0-9_]+$")
    password: str = Field(min_length=6, max_length=64)
    display_name: str | None = Field(default=None, max_length=50)


class LoginIn(BaseModel):
    username: str
    password: str


class UserOut(ORMBase):
    id: UUID
    username: str
    role: Role
    display_name: str | None = None
    is_active: bool
    created_at: datetime


class TokenOut(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut


class RefreshIn(BaseModel):
    refresh_token: str


class UserPatch(BaseModel):
    role: Role | None = None
    is_active: bool | None = None


# ---------------------------------------------------------------- 任务
class ReviewRecordOut(BaseModel):
    action: Literal["submit", "approve", "reject"]
    comment: str | None = None
    by: UserBrief
    at: datetime


class TaskOut(BaseModel):
    id: UUID
    name: str
    description: str | None = None
    assignee: str | None = None
    deadline: date | None = None
    status: TaskStatus
    owner: UserBrief
    current_version: int
    image_count: int
    bbox: BBox | None = None
    last_review: ReviewRecordOut | None = None
    created_at: datetime
    updated_at: datetime

    _bbox_in = field_validator("bbox", mode="before")(_to_bbox)


class TaskCreate(BaseModel):
    name: str = Field(min_length=1, max_length=50)
    description: str | None = Field(default=None, max_length=500)
    assignee: str | None = Field(default=None, max_length=50)
    deadline: date | None = None


class TaskPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=50)
    description: str | None = Field(default=None, max_length=500)
    assignee: str | None = Field(default=None, max_length=50)
    deadline: date | None = None


class SubmitIn(BaseModel):
    comment: str | None = Field(default=None, max_length=1000)


class ReviewIn(BaseModel):
    action: Literal["approve", "reject"]
    comment: str | None = Field(default=None, max_length=1000)


# ---------------------------------------------------------------- 影像
class ImageOut(BaseModel):
    id: UUID
    task_id: UUID
    filename: str
    size_bytes: int
    width: int
    height: int
    crs: str
    resolution_m: float | None = None
    bbox: BBox | None = None
    patches_count: int
    captured_at: datetime | None = None
    preview_url: str | None = None
    created_at: datetime

    _bbox_in = field_validator("bbox", mode="before")(_to_bbox)


class UploadFailure(BaseModel):
    filename: str
    code: str
    message: str


class UploadResult(BaseModel):
    uploaded: list[ImageOut]
    failed: list[UploadFailure]


class ImageList(BaseModel):
    items: list[ImageOut]


# ---------------------------------------------------------------- 推理进度
class ProgressImage(BaseModel):
    image_id: UUID
    inference_id: UUID
    status: InferenceStatus
    patches_total: int
    patches_done: int


class ProgressOut(BaseModel):
    task_id: UUID
    status: InferenceStatus | None = None  # 契约 §3：推理状态，从未推理过 → null
    percent: int = 0                        # 0..100，floor(done/total*100)
    patches_total: int = 0
    patches_done: int = 0
    current_image_id: UUID | None = None
    current_patch: int | None = None
    eta_seconds: int | None = None
    error: str | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    images: list[ProgressImage] = []


class InferStart(BaseModel):
    model: str | None = None
    tta: bool = False
    image_ids: list[UUID] | None = None


class InferAccepted(BaseModel):
    task_id: UUID
    inference_ids: list[UUID]
    patches_total: int


# ---------------------------------------------------------------- 多边形
class PolygonProps(BaseModel):
    id: UUID                    # = feature_id，跨版本稳定
    class_id: int
    confidence: float | None = None
    source: Literal["ai", "manual"]
    area_m2: float
    area_mu: float
    version: int                # 查询的那个版本号
    updated_in_version: int     # 这一行数据最后一次被写入的版本
    modified_by: UserBrief | None = None
    modified_at: datetime
    reason: str | None = None


class PolygonFeature(BaseModel):
    type: Literal["Feature"] = "Feature"
    id: UUID
    geometry: dict
    properties: PolygonProps


class PolygonCollection(BaseModel):
    type: Literal["FeatureCollection"] = "FeatureCollection"
    task_id: UUID
    version: int
    features: list[PolygonFeature]


class PolygonCreate(BaseModel):
    base_version: int
    class_id: int = Field(ge=1, le=7)
    geometry: dict
    reason: str | None = Field(default=None, max_length=200)


class PolygonUpdate(BaseModel):
    base_version: int
    class_id: int | None = Field(default=None, ge=1, le=7)
    geometry: dict | None = None
    reason: str | None = Field(default=None, max_length=200)


class PolygonWriteResult(BaseModel):
    version: int
    feature: PolygonFeature
    affected_ids: list[UUID] = []


class PolygonDeleteResult(BaseModel):
    version: int
    deleted_id: UUID


class VersionOut(BaseModel):
    version: int
    change_type: ChangeType
    change_log: str | None = None
    changed_by: UserBrief | None = None
    changed_at: datetime
    polygon_count: int
    affected_ids: list[UUID] = []


class VersionList(BaseModel):
    items: list[VersionOut]


class RestoreIn(BaseModel):
    base_version: int
    reason: str = Field(min_length=1, max_length=200)


class RestoreOut(BaseModel):
    version: int


# ---------------------------------------------------------------- 统计
class StatsItem(BaseModel):
    class_id: int
    area_m2: float
    area_mu: float
    polygon_count: int
    ratio: float                # 占任务总面积的比例 0..1


class StatsOut(BaseModel):
    task_id: UUID
    version: int
    scope: Literal["task", "bbox", "ids"]
    total_area_m2: float
    total_area_mu: float
    items: list[StatsItem]      # 固定 7 项，缺的补 0


# ---------------------------------------------------------------- 报告
class ReportRequest(BaseModel):
    version: int | None = None
    map_snapshot: str | None = None      # base64 PNG，选填


class ReportOut(BaseModel):
    id: UUID
    task_id: UUID
    version: int
    status: Literal["pending", "ready", "failed"]
    download_url: str | None = None
    error: str | None = None
    created_at: datetime


# ---------------------------------------------------------------- 内部接口
class InferCallback(BaseModel):
    status: Literal["succeeded", "failed"]
    error: str | None = None
    elapsed_ms: int | None = None
    features: dict | None = None
