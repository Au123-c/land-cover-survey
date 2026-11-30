"""【负责人 A】统计 (F7): 直接调存储过程
要求:
- GET /api/v1/tasks/{id}/stats?version=
- 实现: SELECT * FROM sp_recalc_task_stats(:task_id, :version) —— 不要在 Python 里循环算面积
- 返回 {class_id, class_name, polygon_count, area_m2, area_mu}
"""
