"""【负责人 D】多边形读写 (F4/F5/F6) + 版本——签名已定,只填 TODO。
红线: 写操作必须走存储过程 sp_commit_version,禁止手拼事务。
负责人变更(v2 再平衡): 本文件的填空本质是 PostGIS SQL,归 D。
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_session
from app.schemas import PolygonCreate, PolygonPatch, VersionOut

router = APIRouter(tags=["polygons"])


@router.get("/tasks/{task_id}/polygons")
async def list_polygons(task_id: str, version: int | None = None,
                        bbox: str | None = None, classes: str | None = None,
                        session: AsyncSession = Depends(get_session)) -> dict:
    """TODO(A): 返回 FeatureCollection(properties 按 schemas.PolygonProps)。
    - bbox="minLng,minLat,maxLng,maxLat" -> ST_Intersects 视口裁剪(F4 性能关键)
    - classes="1,2,3" -> class_id IN (...)
    - version 缺省 = 任务 current_version
    - 面积列: ST_Area(ST_Transform(geometry,4526)) 直接在 SQL 算"""
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "TODO by A")


@router.post("/tasks/{task_id}/polygons", status_code=201)
async def create_polygon(task_id: str, body: PolygonCreate,
                         session: AsyncSession = Depends(get_session)) -> dict:
    """TODO(A): CALL sp_commit_version(task_id,'manual_edit',log,user,[{...body}])
    返回新版本的该多边形 Feature。权限: reviewer 或任务 owner(见契约矩阵)。"""
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "TODO by A")


@router.patch("/polygons/{polygon_id}")
async def patch_polygon(polygon_id: str, body: PolygonPatch,
                        session: AsyncSession = Depends(get_session)) -> dict:
    """TODO(A): 同上走存储过程 -> 自动 version+1,change_log='manual edit'。
    版本化语义: 改后的多边形作为新版本整体提交,不是 UPDATE 原行。"""
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "TODO by A")


@router.delete("/polygons/{polygon_id}", status_code=204)
async def delete_polygon(polygon_id: str,
                         session: AsyncSession = Depends(get_session)) -> None:
    """TODO(A): 软删 is_deleted=true(统计接口已过滤 is_deleted)。"""
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "TODO by A")


# ---------- 版本 ----------
@router.get("/tasks/{task_id}/versions", response_model=list[VersionOut])
async def list_versions(task_id: str, session: AsyncSession = Depends(get_session)) -> list[VersionOut]:
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "TODO by A")


@router.get("/tasks/{task_id}/versions/{v}/polygons")
async def get_version_polygons(task_id: str, v: int,
                               session: AsyncSession = Depends(get_session)) -> dict:
    """TODO(A): 指定版本的 FeatureCollection(回滚/对比页用,复用 list_polygons 查询构造)。"""
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "TODO by A")
