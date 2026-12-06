"""版本与回退（契约 24–26）。"""
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.models import User
from app.deps import get_current_user, get_db
from app.schemas import PolygonCollection, RestoreIn, RestoreOut, VersionList
from app.services import polygon_service, task_service, version_service
from app.task_state import ensure_action

router = APIRouter(prefix="/tasks", tags=["versions"])


@router.get("/{task_id}/versions", response_model=VersionList, summary="版本列表")
def list_versions(
    task_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    task = task_service.get_task_for_view(db, task_id, user)
    ensure_action(task, "read_result")
    return VersionList(items=version_service.list_versions(db, task.id))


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
