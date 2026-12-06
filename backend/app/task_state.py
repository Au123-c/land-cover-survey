"""任务状态机（契约 §2.2 的代码版）。E 画状态机图时直接照这两个字典画。"""
from app.errors import state_invalid

TRANSITIONS: dict[str, set[str]] = {
    "pending": {"uploading"},
    "uploading": {"pending", "inferring"},              # 影像删光回 pending
    "inferring": {"reviewing", "failed", "uploading"},  # 成功 / 失败 / 取消
    "failed": {"inferring", "pending"},                 # 重试 / 影像删光
    "reviewing": {"done"},
    "done": set(),                                      # P2 再加 {"reviewing"}（重新打开）
}

ALLOWED: dict[str, set[str]] = {   # 操作 → 允许的状态（契约 §2.2 的操作矩阵）
    "patch_task": {"pending", "uploading", "inferring", "reviewing", "failed"},
    "delete_task": {"pending", "uploading", "reviewing", "done", "failed"},
    "upload": {"pending", "uploading", "failed"},
    "infer": {"uploading", "failed"},
    "cancel": {"inferring"},
    "edit_polygon": {"reviewing"},
    "review": {"reviewing"},
    "read_result": {"reviewing", "done"},
}


def ensure_action(task, action: str) -> None:
    if task.status not in ALLOWED[action]:
        raise state_invalid(task.status)


def transition(task, to: str) -> None:
    if to not in TRANSITIONS.get(task.status, set()):
        raise state_invalid(task.status)
    task.status = to
