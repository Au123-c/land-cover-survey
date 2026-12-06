"""多边形读写（契约 20–23、24–26 共用）。

版本模型：多边形行按 valid_from/valid_to 存历史，feature_id 跨版本稳定。
所有写操作都必须带 base_version 并走 sp_commit_version（单事务）。
"""
from uuid import UUID

from shapely import wkt
from shapely.geometry import mapping, shape
from shapely.validation import explain_validity
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.config import settings
from app.errors import geometry_invalid, map_db_error, not_found, validation_error
from app.schemas import PolygonFeature, PolygonProps, UserBrief

MU_PER_M2 = 1 / 666.6667

_GEOJSON_TYPE_OK = {"Polygon", "MultiPolygon"}


# ---------------------------------------------------------------- 读


_LIST_SQL = """
SELECT p.id,
       p.feature_id,
       p.class_id,
       p.confidence,
       p.source,
       ST_AsGeoJSON(p.geometry, 7)::json AS geometry,
       ROUND(fn_area_m2(p.geometry)::numeric, 2)::float8 AS area_m2,
       p.valid_from,
       p.reason,
       p.modified_at,
       u.id AS mod_id,
       u.username AS mod_name
  FROM polygons p
  LEFT JOIN users u ON u.id = p.modified_by
 WHERE p.task_id = :task_id
   AND p.valid_from <= :version
   AND (p.valid_to IS NULL OR p.valid_to > :version)
"""


def list_features(
    db: Session,
    task_id: UUID,
    version: int,
    *,
    bbox: list[float] | None = None,
    ids: list[UUID] | None = None,
    class_ids: list[int] | None = None,
) -> list[PolygonFeature]:
    sql = _LIST_SQL
    params: dict = {"task_id": str(task_id), "version": int(version)}
    if ids:
        # 对外暴露的多边形 ID 是 feature_id（跨版本稳定），不是行主键 id
        sql += " AND p.feature_id = ANY(CAST(:ids AS uuid[]))"
        params["ids"] = [str(i) for i in ids]
    if class_ids:
        sql += " AND p.class_id = ANY(CAST(:classes AS smallint[]))"
        params["classes"] = [int(c) for c in class_ids]
    if bbox:
        sql += (
            " AND ST_Intersects(p.geometry,"
            " ST_MakeEnvelope(:minx, :miny, :maxx, :maxy, 4326))"
        )
        params.update(
            minx=bbox[0], miny=bbox[1], maxx=bbox[2], maxy=bbox[3]
        )
    sql += " ORDER BY p.feature_id"

    rows = db.execute(text(sql), params).mappings().all()
    return [_row_to_feature(r, version) for r in rows]


def _row_to_feature(row, version: int) -> PolygonFeature:
    area_m2 = float(row["area_m2"] or 0.0)
    modified_by = None
    if row["mod_id"] is not None:
        modified_by = UserBrief(id=row["mod_id"], username=row["mod_name"])
    props = PolygonProps(
        id=row["feature_id"],
        class_id=int(row["class_id"]),
        confidence=float(row["confidence"]) if row["confidence"] is not None else None,
        source=row["source"],
        area_m2=round(area_m2, 2),
        area_mu=round(area_m2 * MU_PER_M2, 4),
        version=version,
        updated_in_version=int(row["valid_from"]),
        modified_by=modified_by,
        modified_at=row["modified_at"],
        reason=row["reason"],
    )
    return PolygonFeature(
        type="Feature", id=row["feature_id"], geometry=row["geometry"], properties=props
    )


def get_feature(db: Session, task_id: UUID, version: int, feature_id: UUID) -> PolygonFeature:
    found = list_features(db, task_id, version, ids=[feature_id])
    if not found:
        raise not_found("多边形")
    return found[0]


def task_id_of_feature(db: Session, feature_id: UUID) -> UUID:
    """按对外 ID（feature_id）反查所属任务。

    对外暴露的多边形 id 是 feature_id（跨版本稳定），不是行主键 polygons.id；
    用行主键查会让 PATCH/DELETE /polygons/{id} 全部 404。
    """
    task_id = db.execute(
        text(
            "SELECT task_id FROM polygons "
            "WHERE feature_id = :id AND valid_to IS NULL LIMIT 1"
        ),
        {"id": str(feature_id)},
    ).scalar_one_or_none()
    if task_id is None:
        raise not_found("多边形")
    return task_id


# ---------------------------------------------------------------- 校验


def validate_geometry(geometry) -> dict:
    """契约 §4.5：只接受 Polygon / MultiPolygon，且必须有效、非空、坐标合法。"""
    if not isinstance(geometry, dict):
        raise validation_error("geometry 必须是 GeoJSON 对象")
    gtype = geometry.get("type")
    if gtype not in _GEOJSON_TYPE_OK:
        raise validation_error("geometry.type 只能是 Polygon 或 MultiPolygon")
    try:
        geom = shape(geometry)
    except Exception:
        raise validation_error("geometry 解析失败")
    if geom.is_empty:
        raise validation_error("geometry 不能为空")
    if not geom.is_valid:
        raise geometry_invalid(explain_validity(geom))
    if geom.area <= 0:
        raise validation_error("geometry 面积必须大于 0")

    minx, miny, maxx, maxy = geom.bounds
    if not (-180 <= minx <= 180 and -180 <= maxx <= 180):
        raise validation_error("经度超出范围，可能是经纬度写反")
    if not (-90 <= miny <= 90 and -90 <= maxy <= 90):
        raise validation_error("纬度超出范围，可能是经纬度写反")

    return geometry if gtype == "MultiPolygon" else {"type": "MultiPolygon", "coordinates": [geometry["coordinates"]]}


def wkt_of(geometry: dict) -> str:
    return wkt.dumps(shape(geometry), trim=True)


def geojson_of_feature(db: Session, task_id: UUID, feature_id: UUID, version: int) -> dict:
    return mapping(shape(_feature_geometry(db, task_id, feature_id, version)))


def _feature_geometry(db: Session, task_id: UUID, feature_id: UUID, version: int) -> dict:
    return get_feature(db, task_id, version, feature_id).geometry


# ---------------------------------------------------------------- 写


def commit(
    db: Session,
    task_id: UUID,
    base_version: int,
    change_type: str,
    change_log: str | None,
    user_id: UUID,
    ops: list[dict],
) -> tuple[int, list[UUID]]:
    """调用存储过程提交一个新版本，返回 (新版本号, 受影响 feature_id 列表)。"""
    import json

    if not ops:
        raise validation_error("没有需要提交的变更")
    try:
        row = db.execute(
            text(
                "SELECT o_version, o_affected FROM sp_commit_version("
                ":task_id, :base_version, :change_type, :change_log, :user_id,"
                " CAST(:ops AS jsonb))"
            ),
            {
                "task_id": str(task_id),
                "base_version": int(base_version),
                "change_type": change_type,
                "change_log": change_log,
                # AI 推理写入时没有操作人（存储过程允许 p_user_id 为 NULL），
                # 这里必须显式留 NULL，不能 str(None) 变成 'None' 塞给 uuid 列
                "user_id": None if user_id is None else str(user_id),
                "ops": json.dumps(ops, ensure_ascii=False),
            },
        ).one()
    except DBAPIError as exc:
        db.rollback()
        raise map_db_error(exc) from exc
    return int(row[0]), [UUID(str(x)) for x in (row[1] or [])]


def create_polygon(
    db: Session,
    task,
    user,
    *,
    base_version: int,
    class_id: int,
    geometry: dict,
    reason: str | None,
) -> tuple[int, UUID, list[UUID]]:
    from uuid import uuid4

    geometry = validate_geometry(geometry)
    feature_id = uuid4()
    version, affected = commit(
        db,
        task.id,
        base_version,
        "create",
        reason or "新增多边形",
        user.id,
        [
            {
                "op": "create",
                "feature_id": str(feature_id),
                "class_id": int(class_id),
                "geometry": geometry,
                "source": "manual",
                "reason": reason,
                # P1：CLIP_ENABLED=true 时让存储过程从相邻多边形里扣掉重叠部分
                "clip": settings.CLIP_ENABLED,
            }
        ],
    )
    db.refresh(task)
    return version, feature_id, affected


def update_polygon(
    db: Session,
    task,
    user,
    *,
    polygon_id: UUID,
    base_version: int,
    class_id: int | None,
    geometry: dict | None,
    reason: str | None,
) -> tuple[int, UUID, list[UUID]]:
    op: dict = {"op": "update", "feature_id": str(polygon_id)}
    if geometry is not None:
        op["geometry"] = validate_geometry(geometry)
    if class_id is not None:
        op["class_id"] = int(class_id)
    if len(op) <= 2:
        raise validation_error("至少提供 geometry 或 class_id 之一")
    version, affected = commit(
        db, task.id, base_version, "update", reason or "编辑多边形", user.id, [op]
    )
    db.refresh(task)
    return version, polygon_id, affected


def delete_polygon(
    db: Session,
    task,
    user,
    *,
    polygon_id: UUID,
    base_version: int,
    reason: str | None,
) -> tuple[int, UUID]:
    version, _affected = commit(
        db,
        task.id,
        base_version,
        "delete",
        reason or "删除多边形",
        user.id,
        [{"op": "delete", "feature_id": str(polygon_id)}],
    )
    db.refresh(task)
    return version, polygon_id


def restore_version(
    db: Session, task, user, *, base_version: int, target: int, reason: str
) -> int:
    try:
        row = db.execute(
            text(
                "SELECT sp_restore_version(:task_id, :base_version, :target,"
                " :user_id, :reason)"
            ),
            {
                "task_id": str(task.id),
                "base_version": int(base_version),
                "target": int(target),
                "user_id": str(user.id),
                "reason": reason,
            },
        ).one()
    except DBAPIError as exc:
        db.rollback()
        raise map_db_error(exc) from exc
    db.refresh(task)
    return int(row[0])
