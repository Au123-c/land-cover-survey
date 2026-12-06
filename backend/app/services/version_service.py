"""版本列表（契约 24）。

版本审计有两个来源，必须合并成一个列表：

* `versions` 表：几何写操作（ai_infer/create/update/delete/restore），每个版本一行。
* `reviews` 表：提交/审核（submit/approve/reject）。这几种操作**不改版本号**，
  又因为 `UNIQUE(task_id, version)` 不允许同版本写第二行，所以它们只能落在 reviews 里，
  列表接口用 UNION ALL 合并展示（change_type 取 action，polygon_count 记 0）。
"""
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.schemas import UserBrief, VersionOut

# UNION ALL 的两个分支不能各自带 ORDER BY，只能在外层排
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


def list_versions(db: Session, task_id: UUID) -> list[VersionOut]:
    rows = (
        db.execute(
            text(
                f"SELECT * FROM ({_VERSIONS_SQL} UNION ALL {_REVIEWS_SQL}) t"
                " ORDER BY t.version DESC, t.changed_at DESC"
            ),
            {"task_id": str(task_id)},
        )
        .mappings()
        .all()
    )

    items: list[VersionOut] = []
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
    return items
