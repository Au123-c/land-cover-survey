"""【负责人 A】多边形读写 (F4/F5/F6)
要求:
- GET /api/v1/tasks/{id}/polygons?version=&bbox=&classes=  (视口裁剪用 ST_Intersects)
- POST /api/v1/tasks/{id}/polygons  (人工新增,必须走存储过程 sp_commit_version,禁止手拼事务)
- PATCH /api/v1/polygons/{id}   (属性/几何修改,自动 version+1)
- DELETE 走 is_deleted 软删
"""
