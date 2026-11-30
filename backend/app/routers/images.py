"""【负责人 A】影像独立路由(契约 §3 的 DELETE /images/{id} 不在 /tasks 前缀下)。
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_session

router = APIRouter(tags=["images"])


@router.delete("/images/{image_id}", status_code=204)
async def delete_image(image_id: str, session: AsyncSession = Depends(get_session)) -> None:
    """TODO(A): 软删或硬删 images 行(表上有 ON DELETE CASCADE,硬删会连带 inferences/polygons
    链式清理——确认业务口径后再选;权限: 任务 owner 或 admin)。
    同时 TODO(A): 删除磁盘文件 UPLOAD_DIR/<filename>,避免存储泄漏。
    """
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "TODO by A")
