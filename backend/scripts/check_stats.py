"""临时校验：统计接口是否固定 7 项、ratio 之和是否≈1（跑完即删）。

用法（容器内）: python /app/scripts/check_stats.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import requests

BASE = "http://localhost:8000"
token = requests.post(
    BASE + "/api/v1/auth/login",
    json={"username": "admin", "password": "admin123"},
    timeout=10,
).json()["access_token"]
headers = {"Authorization": "Bearer " + token}

items = requests.get(
    BASE + "/api/v1/tasks", headers=headers, params={"page": 1, "page_size": 100}, timeout=10
).json()["items"]
print("tasks:", [(t["name"], t["status"]) for t in items][:6])

picked = [t for t in items if t["status"] in ("reviewing", "done")]
if not picked:
    raise SystemExit("没有 reviewing/done 的任务，先跑 e2e_p0.py")

task = picked[0]
stats = requests.get(
    f"{BASE}/api/v1/tasks/{task['id']}/stats", headers=headers, timeout=30
).json()
print("task", task["name"], "version", stats["version"], "scope", stats["scope"])
print("items", len(stats["items"]), "class_ids", [i["class_id"] for i in stats["items"]])
print("ratio sum", round(sum(i["ratio"] for i in stats["items"]), 6))
area_sum = round(sum(i["area_m2"] for i in stats["items"]), 2)
print("area sum", area_sum, "total", stats["total_area_m2"])
assert len(stats["items"]) == 7, "统计必须固定 7 项"
assert abs(sum(i["ratio"] for i in stats["items"]) - 1) < 1e-3, "ratio 之和必须≈1"
assert abs(area_sum - stats["total_area_m2"]) <= max(1.0, stats["total_area_m2"] * 1e-6)
print("RATIO OK")
