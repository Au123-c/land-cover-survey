"""面积统计（契约 27）。

面积一律由数据库算（fn_area_m2 → EPSG:4526 等积投影），Python 只做比例。
"""
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.errors import validation_error
from app.schemas import StatsItem, StatsOut


def get_stats(
    db: Session,
    task,
    *,
    version: int | None = None,
    bbox: list[float] | None = None,
    ids: list[UUID] | None = None,
) -> StatsOut:
    if bbox and ids:
        raise validation_error("bbox 与 ids 不能同时指定")

    target = int(version if version is not None else task.current_version)
    has_bbox = bbox is not None
    minx, miny, maxx, maxy = (bbox or [0, 0, 0, 0])

    rows = db.execute(
        text(
            """
            SELECT class_id, area_m2, area_mu, polygon_count
              FROM sp_recalc_task_stats(
                   :task_id, :version,
                   CASE WHEN :has_bbox THEN ST_MakeEnvelope(:minx, :miny, :maxx, :maxy, 4326)
                        ELSE NULL END,
                   CASE WHEN :has_ids THEN CAST(:ids AS uuid[]) ELSE NULL END)
            """
        ),
        {
            "task_id": str(task.id),
            "version": target,
            "has_bbox": has_bbox,
            "minx": minx,
            "miny": miny,
            "maxx": maxx,
            "maxy": maxy,
            "has_ids": bool(ids),
            "ids": [str(i) for i in (ids or [])],
        },
    ).mappings().all()

    items = [
        StatsItem(
            class_id=int(r["class_id"]),
            area_m2=float(r["area_m2"] or 0),
            area_mu=float(r["area_mu"] or 0),
            polygon_count=int(r["polygon_count"] or 0),
            ratio=0.0,
        )
        for r in rows
    ]
    total = sum(i.area_m2 for i in items)
    if total > 0:
        for item in items:
            item.ratio = round(item.area_m2 / total, 4)

    scope = "bbox" if bbox else ("ids" if ids else "task")
    return StatsOut(
        task_id=task.id,
        version=target,
        scope=scope,
        total_area_m2=round(total, 2),
        total_area_mu=round(total / 666.6667, 4),
        items=items,
    )
