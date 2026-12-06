"""契约 §7 的 P0 闭环端到端自测（真容器、真 worker、真 mock 推理）。

整条链路都在容器里跑：本脚本 → backend API → Celery worker → inference 服务
→ Redis pubsub 进度 → 回调写版本 → 再读出来校验。与 pytest 的区别是
**不 mock 任何东西**（pytest 里推理是直接改库跳过的）。

用法（在 lailcs 目录下，栈已起来）：
    docker exec lailcs-backend-1 python /app/scripts/e2e_p0.py

环境变量：
    API_BASE  默认 http://localhost:8000（容器内即本机 backend）
    E2E_TIMEOUT 推理等待上限秒数，默认 180

覆盖的 13 步：登录 → 建任务 → 上传影像 → 启动分析 → 进度到 100%
→ 多边形入库（class_id 1..7）→ 属性卡（面积/亩/版本）→ 画新多边形
→ 改类别 → 删多边形 → 版本链（ai_infer/create/update/delete）
→ 统计 7 行 → 提交审核 → 审核通过 → 导出 GeoJSON。
"""
from __future__ import annotations

import io
import json
import os
import sys
import time
import uuid
from pathlib import Path

import httpx
import numpy as np
import rasterio
from rasterio.transform import from_origin

API = os.getenv("API_BASE", "http://localhost:8000")
TIMEOUT = float(os.getenv("E2E_TIMEOUT", "180"))
TIF = Path("/tmp/e2e_loveda.tif")

failures: list[str] = []


def check(cond: bool, msg: str) -> None:
    if cond:
        print(f"  ✓ {msg}")
    else:
        print(f"  ✗ {msg}")
        failures.append(msg)


def make_tif(path: Path, width: int = 2048, height: int = 1536) -> None:
    """30m 分辨率、EPSG:32650 的假影像（2048×1536 → patches_count=2×2）。"""
    transform = from_origin(500000, 3400000, 30, 30)
    data = np.random.randint(0, 255, (3, height, width), dtype=np.uint8)
    path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(
        path, "w", driver="GTiff", width=width, height=height, count=3,
        dtype="uint8", crs="EPSG:32650", transform=transform,
    ) as dst:
        dst.write(data)


def main() -> int:
    c = httpx.Client(base_url=API, timeout=60.0)
    print(f"[1] 登录 {API}")
    r = c.post("/api/v1/auth/login", json={"username": "admin", "password": "admin123"})
    if r.status_code != 200:
        print(f"  登录失败：{r.status_code} {r.text[:200]}")
        print("  提示：先跑 alembic upgrade head 或 scripts/seed_users.py 灌种子账号")
        return 1
    admin = r.json()
    ha = {"Authorization": f"Bearer {admin['access_token']}"}
    check(admin["expires_in"] == 86400, f"expires_in=86400（实际 {admin['expires_in']}）")

    r = c.post("/api/v1/auth/login", json={"username": "reviewer1", "password": "123456"})
    hr = {"Authorization": f"Bearer {r.json()['access_token']}"} if r.status_code == 200 else {}
    check(r.status_code == 200, "reviewer1 可登录")

    print("[2] 建任务")
    name = f"E2E-{uuid.uuid4().hex[:8]}"
    r = c.post("/api/v1/tasks", json={"name": name, "description": "P0 闭环自测"}, headers=ha)
    check(r.status_code == 201, f"建任务 201（实际 {r.status_code}）")
    task = r.json()
    tid = task["id"]
    check(task["status"] == "pending" and task["current_version"] == 0,
          f"初始 pending / current_version=0（实际 {task['status']}/{task['current_version']}）")

    print("[3] 上传影像")
    make_tif(TIF)
    with TIF.open("rb") as fh:
        r = c.post(f"/api/v1/tasks/{tid}/images",
                   files=[("files", (TIF.name, fh, "image/tiff"))], headers=ha)
    check(r.status_code == 201, f"上传 201（实际 {r.status_code} {r.text[:200]}）")
    up = r.json()
    check(len(up["uploaded"]) == 1 and not up["failed"], f"uploaded=1 failed=0（实际 {up}）")
    img = up["uploaded"][0]
    check(img["patches_count"] == 4, f"patches_count=4（实际 {img['patches_count']}）")
    check(img["resolution_m"] is not None and img["bbox"] and img["crs"].upper().startswith("EPSG:32650"),
          f"元数据齐全 crs={img['crs']} res={img['resolution_m']} bbox={img['bbox']}")

    print("[4] 启动分析")
    r = c.post(f"/api/v1/tasks/{tid}/infer", json={}, headers=ha)
    check(r.status_code == 202, f"202 Accepted（实际 {r.status_code} {r.text[:200]}）")
    acc = r.json()
    check(acc["patches_total"] == 4, f"patches_total=4（实际 {acc['patches_total']}）")

    print("[5] 轮询进度直到完成")
    deadline = time.time() + TIMEOUT
    prog: dict = {}
    seen_percent: list[int] = []
    while time.time() < deadline:
        r = c.get(f"/api/v1/tasks/{tid}/progress", headers=ha)
        prog = r.json()
        seen_percent.append(prog["percent"])
        if prog["status"] in ("succeeded", "failed", "cancelled"):
            break
        time.sleep(1)
    check(prog.get("status") == "succeeded", f"进度终态 succeeded（实际 {prog.get('status')} {prog.get('error')}）")
    check(prog.get("percent") == 100, f"percent=100（实际 {prog.get('percent')}）")
    check(len(prog.get("images", [])) == 1, f"images 明细 1 条（实际 {len(prog.get('images', []))}）")

    print("[6] 任务转 reviewing + AI 版本落库")
    r = c.get(f"/api/v1/tasks/{tid}", headers=ha)
    task = r.json()
    check(task["status"] == "reviewing", f"status=reviewing（实际 {task['status']}）")
    check(task["current_version"] >= 1, f"current_version>=1（实际 {task['current_version']}）")
    ai_version = task["current_version"]

    print("[7] 读多边形（AI 结果）")
    r = c.get(f"/api/v1/tasks/{tid}/polygons", headers=ha)
    check(r.status_code == 200, f"GET polygons 200（实际 {r.status_code}）")
    fc = r.json()
    check(len(fc["features"]) > 0, f"AI 产出 {len(fc['features'])} 个多边形")
    classes = {f["properties"]["class_id"] for f in fc["features"]}
    check(classes <= set(range(1, 8)), f"class_id 全在 1..7（实际 {sorted(classes)}）")
    p0 = fc["features"][0]["properties"]
    check(p0["area_m2"] > 0 and p0["area_mu"] > 0 and p0["version"] == ai_version,
          f"属性卡：area_m2={p0['area_m2']} area_mu={p0['area_mu']} version={p0['version']}")
    check(p0["source"] in ("ai", "manual"), f"source={p0['source']}")

    print("[8] 统计（7 行 + ratio 和≈1）")
    r = c.get(f"/api/v1/tasks/{tid}/stats", headers=ha)
    check(r.status_code == 200, f"GET stats 200（实际 {r.status_code}）")
    st = r.json()
    check(len(st["items"]) == 7 and [i["class_id"] for i in st["items"]] == [1, 2, 3, 4, 5, 6, 7],
          "统计固定 7 行且 class_id 递增")
    check(abs(sum(i["ratio"] for i in st["items"]) - 1) < 0.01,
          f"ratio 和≈1（实际 {sum(i['ratio'] for i in st['items']):.4f}）")
    check(st["total_area_m2"] > 0, f"总面积 {st['total_area_m2']} m²")

    print("[9] 画新多边形（手工）")
    base = task["current_version"]
    square = {"type": "Polygon", "coordinates": [[
        [120.000, 30.000], [120.002, 30.000], [120.002, 30.002], [120.000, 30.002], [120.000, 30.000],
    ]]}
    r = c.post(f"/api/v1/tasks/{tid}/polygons",
               json={"base_version": base, "class_id": 2, "geometry": square, "reason": "e2e 新增"},
               headers=ha)
    check(r.status_code == 201, f"POST polygon 201（实际 {r.status_code} {r.text[:200]}）")
    created = r.json()
    new_id = created["feature"]["id"]
    check(created["version"] == base + 1, f"版本 +1 → {created['version']}")
    check(created["feature"]["properties"]["source"] == "manual", "source=manual")

    print("[10] 改类别（置信度保留、source 变 manual）")
    r = c.patch(f"/api/v1/polygons/{new_id}",
                json={"base_version": created["version"], "class_id": 4, "reason": "e2e 改类别"},
                headers=ha)
    check(r.status_code == 200, f"PATCH polygon 200（实际 {r.status_code} {r.text[:200]}）")
    patched = r.json()
    check(patched["feature"]["properties"]["class_id"] == 4, "class_id 已改为 4(水体)")
    check(patched["version"] == created["version"] + 1, f"版本 +1 → {patched['version']}")

    print("[11] 删多边形")
    r = c.delete(f"/api/v1/polygons/{new_id}",
                 params={"base_version": patched["version"], "reason": "e2e 删除"}, headers=ha)
    check(r.status_code == 200, f"DELETE polygon 200（实际 {r.status_code} {r.text[:200]}）")
    deleted = r.json()
    check(deleted["deleted_id"] == new_id, "返回 deleted_id")
    r = c.get(f"/api/v1/tasks/{tid}/polygons", params={"version": deleted["version"]}, headers=ha)
    check(all(f["id"] != new_id for f in r.json()["features"]), f"v{deleted['version']} 快照里已没有该多边形")

    print("[12] 版本链")
    r = c.get(f"/api/v1/tasks/{tid}/versions", headers=ha)
    check(r.status_code == 200, f"GET versions 200（实际 {r.status_code}）")
    vers = r.json()["items"]
    kinds = [v["change_type"] for v in vers]
    for want in ("ai_infer", "create", "update", "delete"):
        check(want in kinds, f"版本链含 {want}")
    check([v["version"] for v in vers] == sorted([v["version"] for v in vers], reverse=True),
          "版本按号倒序")

    print("[13] 提交审核 → 审核通过")
    r = c.post(f"/api/v1/tasks/{tid}/submit", json={"comment": "e2e 提交"}, headers=ha)
    check(r.status_code == 200, f"submit 200（实际 {r.status_code} {r.text[:200]}）")
    submitted = r.json()
    check(submitted["last_review"]["action"] == "submit", "last_review=submit")
    check(submitted["current_version"] == deleted["version"], "提交不改版本号")
    r = c.post(f"/api/v1/tasks/{tid}/review", json={"action": "approve", "comment": "e2e 通过"}, headers=hr)
    check(r.status_code == 200, f"review 200（实际 {r.status_code} {r.text[:200]}）")
    check(r.json()["status"] == "done", f"任务 done（实际 {r.json()['status']}）")

    print("[14] 导出 GeoJSON")
    r = c.get(f"/api/v1/tasks/{tid}/export", params={"format": "geojson"}, headers=ha)
    check(r.status_code == 200, f"export 200（实际 {r.status_code}）")
    check(r.headers.get("content-type", "").startswith("application/geo+json"),
          f"content-type={r.headers.get('content-type')}")
    gj = json.loads(r.content)
    check(gj["type"] == "FeatureCollection" and len(gj["features"]) > 0,
          f"导出 {len(gj['features'])} 个要素")
    check("filename*=UTF-8''" in r.headers.get("content-disposition", ""), "文件名走 RFC5987")

    print()
    if failures:
        print(f"E2E FAILED（{len(failures)} 项）")
        for f in failures:
            print("  -", f)
        return 1
    print("E2E OK: 契约 §7 十三步闭环全部通过（上传→AI 推理→版本→统计→编辑→审核→导出）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
