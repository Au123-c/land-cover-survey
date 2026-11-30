"""【负责人 A】任务 CRUD (F1) + 状态机流转
要求:
- GET/POST /api/v1/tasks, GET/PATCH/DELETE /api/v1/tasks/{id}
- POST /api/v1/tasks/{id}/images  (F2 上传,校验 GeoTIFF 仿射变换,写 images 表)
- 状态机: pending->uploading->inferring->reviewing->done / failed,非法流转返回 409
- 同名任务返回 409(详见任务清单-按人.md §A)
"""
