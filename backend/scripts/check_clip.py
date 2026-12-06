"""临时校验：重叠多边形裁剪（CLIP_ENABLED=true 时的 P1 行为）。

用法（容器内）: CLIP_ENABLED=true python /app/scripts/check_clip.py
跑完即删。
"""
import os
import sys
import uuid

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import requests
from sqlalchemy import text

from app.db.database import SessionLocal

BASE = "http://localhost:8000"
CLIP = os.getenv("CLIP_ENABLED", "false").lower() == "true"

token = requests.post(
    BASE + "/api/v1/auth/login",
    json={"username": "surveyor1", "password": "123456"},
    timeout=10,
).json()["access_token"]
headers = {"Authorization": "Bearer " + token}


def square(x0, y0, x1, y1):
    return {
        "type": "Polygon",
        "coordinates": [[[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]],
    }


name = "CLIP-" + uuid.uuid4().hex[:8]
task = requests.post(BASE + "/api/v1/tasks", headers=headers, json={"name": name}, timeout=10).json()

with SessionLocal() as db:
    db.execute(text("UPDATE tasks SET status='reviewing' WHERE id=:i"), {"i": task["id"]})
    db.commit()

a = requests.post(
    f"{BASE}/api/v1/tasks/{task['id']}/polygons",
    headers=headers,
    json={"base_version": 0, "class_id": 2, "geometry": square(110.0, 30.0, 110.02, 30.02), "reason": "A"},
    timeout=10,
).json()
print("A ->", a["version"], "area", round(a["feature"]["properties"]["area_m2"], 1))

b = requests.post(
    f"{BASE}/api/v1/tasks/{task['id']}/polygons",
    headers=headers,
    json={"base_version": a["version"], "class_id": 4, "geometry": square(110.01, 30.01, 110.03, 30.03), "reason": "B"},
    timeout=10,
).json()
print("B ->", b["version"], "affected", len(b["affected_ids"]), "clip", CLIP)
assert len(b["affected_ids"]) == (2 if CLIP else 1), f"affected={b['affected_ids']}"

cur = requests.get(
    f"{BASE}/api/v1/tasks/{task['id']}/polygons", headers=headers, params={"version": b["version"]}, timeout=10
).json()
for f in cur["features"]:
    print("  ", f["properties"]["class_id"], round(f["properties"]["area_m2"], 1), "reason", f["properties"]["reason"])
areas = {f["properties"]["class_id"]: f["properties"]["area_m2"] for f in cur["features"]}
if CLIP:
    assert areas[2] < 5_000_000, "A 应被裁掉重叠部分"
print("CLIP OK (clip=%s)" % CLIP)
