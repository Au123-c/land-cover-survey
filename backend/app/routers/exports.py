"""导出与报告（契约 28–30）。"""
import shutil
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from starlette.background import BackgroundTask

from app.db.models import User
from app.deps import get_current_user, get_db
from app.errors import validation_error
from app.schemas import ReportOut, ReportRequest
from app.services import export_service, report_service, task_service
from app.task_state import ensure_action

router = APIRouter(prefix="/tasks", tags=["exports"])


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


@router.get("/{task_id}/export", summary="导出成果")
def export(
    task_id: UUID,
    format: str = Query("geojson", pattern="^(geojson|shapefile|kml)$"),
    crs: str = Query("EPSG:4326", pattern="^(EPSG:4326|EPSG:4526)$"),
    version: int | None = Query(None),
    bbox: str | None = Query(None),
    ids: str | None = Query(None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    task = task_service.get_task_for_view(db, task_id, user)
    ensure_action(task, "read_result")
    tmpdir, filename, media_type, path = export_service.export(
        db,
        task,
        fmt=format,
        version=version,
        bbox=_parse_bbox(bbox),
        ids=_parse_ids(ids),
        crs=crs,
    )
    return FileResponse(
        path,
        media_type=media_type,
        headers={"Content-Disposition": export_service.content_disposition(filename)},
        background=BackgroundTask(shutil.rmtree, tmpdir, True),
    )


@router.post(
    "/{task_id}/report",
    response_model=ReportOut,
    status_code=202,
    summary="生成 PDF 报告",
)
def create_report(
    task_id: UUID,
    body: ReportRequest | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    task = task_service.get_task_for_view(db, task_id, user)
    ensure_action(task, "read_result")
    version = body.version if body else None
    snapshot = body.map_snapshot if body else None
    data = report_service.create_report(task, version, snapshot)
    return ReportOut(**data)


@router.get("/{task_id}/report/{report_id}", summary="查询报告")
def get_report(
    task_id: UUID,
    report_id: str,
    download: int = Query(0),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    task = task_service.get_task_for_view(db, task_id, user)
    ensure_action(task, "read_result")
    data = report_service.get_report(str(task.id), report_id)
    if not download:
        return ReportOut(**data)
    if data["status"] != "ready" or not data.get("download_url"):
        raise validation_error("报告尚未生成完成")
    path = report_service.report_path(report_id)
    return FileResponse(
        path,
        media_type="application/pdf",
        headers={
            "Content-Disposition": export_service.content_disposition(
                f"{task.name}_报告.pdf"
            )
        },
    )
