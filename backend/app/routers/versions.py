"""版本与回退（契约 24–26）。"""
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.models import User
from app.deps import get_current_user, get_db
from app.schemas import (
    PolygonCollection,
    RestoreIn,
    RestoreOut,
    UserBrief,
    VersionList,
    VersionOut,
)
from app.services import polygon_service, task_service
from app.task_state import ensure_action

router = APIRouter(prefix="/tasks", tags=["versions"])

_VERSIONS_SQL = """
SELECT v.version,
       v.change_type,
       v.change_log,
       v.changed_at,
       v.polygon_count,
       v.affected_ids,
       u.id AS user_id,
       u.username AS username
  FROM versions v
  LEFT JOIN users u ON u.id = v.changed_by
 WHERE v.task_id = :task_id
"""

_REVIEWS_SQL = """
SELECT r.version,
       r.action AS change_type,
       r.comment AS change_log,
       r.created_at AS changed_at,
       0 AS polygon_count,
       CAST('{}' AS uuid[]) AS affected_ids,
       u.id AS user_id,
       u.username AS username
  FROM reviews r
  LEFT JOIN users u ON u.id = r.reviewer_id
 WHERE r.task_id = :task_id
"""


@router.get("/{task_id}/versions", response_model=VersionList, summary="版本列表")
def list_versions(
    task_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    task = task_service.get_task_for_view(db, task_id, user)
    ensure_action(task, "read_result")
    rows = db.execute(
        text(f"SELECT * FROM ({_VERSIONS_SQL} UNION ALL {_REVIEWS_SQL}) t"
             " ORDER BY t.version DESC, t.changed_at DESC"),
        {"task_id": str(task.id)},
    ).mappings().all()

    items = []
    for row in rows:
        changed_by = None
        if row["user_id"] is not None:
            changed_by = UserBrief(id=row["user_id"], username=row["username"])
        items.append(
            VersionOut(
                version=int(row["version"]),
                change_type=row["change_type"],
                change_log=row["change_log"],
                changed_by=changed_by,
                changed_at=row["changed_at"],
                polygon_count=int(row["polygon_count"] or 0),
                affected_ids=[UUID(str(x)) for x in (row["affected_ids"] or [])],
            )
        )
    return VersionList(items=items)


@router.get(
    "/{task_id}/versions/{version}",
    response_model=PolygonCollection,
    summary="指定版本的多边形",
)
def get_version(
    task_id: UUID,
    version: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    task = task_service.get_task_for_view(db, task_id, user)
    ensure_action(task, "read_result")
    features = polygon_service.list_features(db, task.id, version)
    return PolygonCollection(
        type="FeatureCollection", task_id=task.id, version=version, features=features
    )


@router.post(
    "/{task_id}/versions/{version}/restore", response_model=RestoreOut, summary="回退到指定版本"
)
def restore(
    task_id: UUID,
    version: int,
    body: RestoreIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    task = task_service.get_task_for_edit(db, task_id, user, lock=True)
    ensure_action(task, "edit_polygon")
    new_version = polygon_service.restore_version(
        db, task, user, base_version=body.base_version, target=version, reason=body.reason
    )
    db.commit()
    return RestoreOut(version=new_version)
