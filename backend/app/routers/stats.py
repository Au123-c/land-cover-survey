"""面积统计（契约 27）。"""
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db.models import User
from app.deps import get_current_user, get_db
from app.errors import validation_error
from app.schemas import StatsOut
from app.services import stats_service, task_service
from app.task_state import ensure_action

router = APIRouter(prefix="/tasks", tags=["stats"])


def _parse_bbox(raw: str | None) -> list[float] | None:
    if not raw:
        return None
    try:
        parts = [float(x) for x in raw.split(",")]
    except ValueError:
        raise validation_error("bbox 格式应为 minx,miny,maxx,maxy")
    if len(parts) != 4:
        raise validation_error("bbox 需要 4 个数字")
    return parts


def _parse_ids(raw: str | None) -> list[UUID] | None:
    if not raw:
        return None
    try:
        return [UUID(x.strip()) for x in raw.split(",") if x.strip()]
    except ValueError:
        raise validation_error("ids 必须是逗号分隔的 UUID")


@router.get("/{task_id}/stats", response_model=StatsOut, summary="面积统计")
def get_stats(
    task_id: UUID,
    version: int | None = Query(None),
    bbox: str | None = Query(None),
    ids: str | None = Query(None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    task = task_service.get_task_for_view(db, task_id, user)
    ensure_action(task, "read_result")
    return stats_service.get_stats(
        db, task, version=version, bbox=_parse_bbox(bbox), ids=_parse_ids(ids)
    )
