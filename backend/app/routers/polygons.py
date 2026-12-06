"""多边形（契约 20–23）。所有写操作带 base_version，走 sp_commit_version。"""
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.db.models import User
from app.deps import get_current_user, get_db
from app.errors import not_found
from app.schemas import (
    PolygonCollection,
    PolygonCreate,
    PolygonDeleteResult,
    PolygonUpdate,
    PolygonWriteResult,
)
from app.services import polygon_service, task_service
from app.task_state import ensure_action

router = APIRouter(tags=["polygons"])


def _parse_bbox(raw: str | None) -> list[float] | None:
    if not raw:
        return None
    try:
        parts = [float(x) for x in raw.split(",")]
    except ValueError:
        from app.errors import validation_error

        raise validation_error("bbox 格式应为 minx,miny,maxx,maxy")
    if len(parts) != 4:
        from app.errors import validation_error

        raise validation_error("bbox 需要 4 个数字")
    return parts


def _task_of_polygon(db: Session, polygon_id: UUID) -> UUID:
    # 对外暴露的 id 是 feature_id（跨版本稳定），不是行主键 polygons.id
    task_id = db.execute(
        text(
            "SELECT task_id FROM polygons "
            "WHERE feature_id = :id AND valid_to IS NULL LIMIT 1"
        ),
        {"id": str(polygon_id)},
    ).scalar_one_or_none()
    if task_id is None:
        raise not_found("多边形")
    return task_id


@router.get(
    "/tasks/{task_id}/polygons", response_model=PolygonCollection, summary="查询多边形"
)
def list_polygons(
    task_id: UUID,
    version: int | None = Query(None),
    bbox: str | None = Query(None, description="minx,miny,maxx,maxy"),
    class_ids: str | None = Query(None, description="逗号分隔，如 2,4"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    task = task_service.get_task_for_view(db, task_id, user)
    ensure_action(task, "read_result")
    target = int(version if version is not None else task.current_version)
    classes = [int(c) for c in class_ids.split(",")] if class_ids else None
    features = polygon_service.list_features(
        db, task.id, target, bbox=_parse_bbox(bbox), class_ids=classes
    )
    return PolygonCollection(
        type="FeatureCollection", task_id=task.id, version=target, features=features
    )


@router.post(
    "/tasks/{task_id}/polygons",
    response_model=PolygonWriteResult,
    status_code=201,
    summary="新增多边形",
)
def create_polygon(
    task_id: UUID,
    body: PolygonCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    task = task_service.get_task_for_edit(db, task_id, user, lock=True)
    ensure_action(task, "edit_polygon")
    version, feature_id, affected = polygon_service.create_polygon(
        db,
        task,
        user,
        base_version=body.base_version,
        class_id=body.class_id,
        geometry=body.geometry,
        reason=body.reason,
    )
    db.commit()
    feature = polygon_service.get_feature(db, task.id, version, feature_id)
    return PolygonWriteResult(version=version, feature=feature, affected_ids=affected)


@router.patch(
    "/polygons/{polygon_id}", response_model=PolygonWriteResult, summary="修改多边形"
)
def update_polygon(
    polygon_id: UUID,
    body: PolygonUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    task_id = _task_of_polygon(db, polygon_id)
    task = task_service.get_task_for_edit(db, task_id, user, lock=True)
    ensure_action(task, "edit_polygon")
    version, _, affected = polygon_service.update_polygon(
        db,
        task,
        user,
        polygon_id=polygon_id,
        base_version=body.base_version,
        class_id=body.class_id,
        geometry=body.geometry,
        reason=body.reason,
    )
    db.commit()
    feature = polygon_service.get_feature(db, task.id, version, polygon_id)
    return PolygonWriteResult(version=version, feature=feature, affected_ids=affected)


@router.delete(
    "/polygons/{polygon_id}", response_model=PolygonDeleteResult, summary="删除多边形"
)
def delete_polygon(
    polygon_id: UUID,
    base_version: int = Query(..., ge=0),
    reason: str | None = Query(None, max_length=200),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    task_id = _task_of_polygon(db, polygon_id)
    task = task_service.get_task_for_edit(db, task_id, user, lock=True)
    ensure_action(task, "edit_polygon")
    version, deleted_id = polygon_service.delete_polygon(
        db,
        task,
        user,
        polygon_id=polygon_id,
        base_version=base_version,
        reason=reason,
    )
    db.commit()
    return PolygonDeleteResult(version=version, deleted_id=deleted_id)
