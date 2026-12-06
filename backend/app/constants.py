"""类别常量：与契约 §2.3 完全一致。class_id 只在这里定义一次。"""

# class_id: (英文 key, 中文名, 颜色)
CLASSES: dict[int, tuple[str, str, str]] = {
    1: ("background", "背景", "#D9D9D9"),
    2: ("building", "建筑", "#E53935"),
    3: ("road", "道路", "#757575"),
    4: ("water", "水体", "#1E88E5"),
    5: ("barren", "裸地", "#9E9D24"),
    6: ("vegetation", "植被", "#43A047"),
    7: ("agriculture", "农田", "#FDD835"),
}

VALID_CLASS_IDS: set[int] = set(CLASSES)          # {1..7}，接口只接受这几个值
CLASS_NAMES: dict[int, str] = {cid: name for cid, (_, name, _) in CLASSES.items()}
CLASS_KEYS: dict[int, str] = {cid: key for cid, (key, _, _) in CLASSES.items()}

NUM_CLASSES = len(CLASSES)                        # 7
MU_PER_M2 = 1 / 666.6667                          # 1 亩 = 666.6667 m²

# 推理侧 LoveDA native 0..6 → SQL class_id 1..7 的偏移，只在 vectorize 里加一次
LIVEDA_TO_CLASS_OFFSET = 1

# 任务状态（契约 §2.2）
TASK_STATUSES = ("pending", "uploading", "inferring", "reviewing", "done", "failed")
# 推理状态（契约 §5）
INFERENCE_STATUSES = ("queued", "running", "succeeded", "failed", "cancelled")
# 版本变更类型（契约 §3 Version.change_type）
CHANGE_TYPES = ("ai_infer", "create", "update", "delete", "restore")
# 审核动作（契约 §3 ReviewRecord.action）
REVIEW_ACTIONS = ("submit", "approve", "reject")
ROLES = ("surveyor", "reviewer", "admin")

# 导出属性短名（契约 §4.7，shapefile 字段名 ≤10 字符）
EXPORT_FIELDS = [
    "poly_id", "cls_id", "cls_name", "conf", "source",
    "area_m2", "area_mu", "version", "mod_by", "mod_at",
]
