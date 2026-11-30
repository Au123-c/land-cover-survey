"""【负责人 D】统计 (F7)——签名已定,只填 TODO。(v2 再平衡:空间 SQL 归 D)
红线: 直接调存储过程 sp_recalc_task_stats,禁止 Python 循环算面积。
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_session
from app.schemas import StatsRow

router = APIRouter(tags=["stats"])

# class_id -> 中文名(唯一一份;前后端都别再维护类名表)
CLASS_NAMES = {1: "背景", 2: "建筑", 3: "道路", 4: "水体", 5: "裸地", 6: "植被", 7: "农田"}


@router.get("/tasks/{task_id}/stats", response_model=list[StatsRow])
async def get_stats(task_id: str, version: int | None = None,
                    session: AsyncSession = Depends(get_session)) -> list[StatsRow]:
    """TODO(D): SELECT * FROM sp_recalc_task_stats(:task_id, :version)
    -> 映射 StatsRow(class_name 存储过程不返回,从上面 CLASS_NAMES 取)。"""
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "TODO by A")
