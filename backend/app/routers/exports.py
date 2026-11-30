"""【负责人 E】导出 (F8)——签名已定,只填 TODO。(v2 再平衡: E 边实现边写测试)"""
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_session
from app.services import export_service

router = APIRouter(tags=["exports"])


@router.get("/tasks/{task_id}/export")
async def export_task(task_id: str, format: str = "geojson", bbox: str | None = None,
                      session: AsyncSession = Depends(get_session)) -> Response:
    """TODO(A): format 校验(geojson|shp|kml,否则 400)
    -> export_service.to_geojson/to_shp/to_kml(bbox 过滤同 list_polygons)
    -> 文件流,Content-Disposition 附件。"""
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "TODO by A")


@router.post("/tasks/{task_id}/report", status_code=202)
async def gen_report(task_id: str, session: AsyncSession = Depends(get_session)) -> dict:
    """TODO(A): celery 派发生成 PDF -> {report_id}。可降级项(最后做)。"""
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "TODO by A")


@router.get("/tasks/{task_id}/report/{report_id}")
async def get_report(task_id: str, report_id: str,
                     session: AsyncSession = Depends(get_session)) -> Response:
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "TODO by A")
