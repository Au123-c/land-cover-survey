"""B1 验收脚本（auth 种子 + 三种导出物回读）。

不是单元测试，而是"答辩/交付前跑一遍就能出证据"的验收脚本，全部用 assert 断言，
任何一条不满足就非零退出。用法（在 lailcs 目录下）：

    docker run --rm --network lailcs_default -v $PWD/backend:/app -w /app \
      -e DATABASE_URL="postgresql+psycopg2://lailcs:changeme@db:5432/lailcs" \
      -e REDIS_URL="redis://redis:6379/0" -e PYTHONPATH=/app \
      lailcs-backend:dev python scripts/acceptance_b1.py

检查项：
  A. 三个种子账号可登录、expires_in=86400、错密码是 401 AUTH_INVALID_CREDENTIALS、健康检查 200
  B. GeoJSON：属性正好 10 个短名、cls_name 中文、几何可被 shapely/GIS 库解析、RFC5987 文件名
  C. Shapefile：zip 内 .shp/.shx/.dbf/.prj/.cpg 齐全、.cpg=UTF-8、pyogrio 能回读
  D. KML：合法 XML、Placemark 数与要素数一致、name 含中文类名
  E. KML + EPSG:4526 必须 422（KML 只允许 4326）
"""
from __future__ import annotations

import io
import json
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import geopandas as gpd
import pyogrio
from fastapi.testclient import TestClient
from shapely.geometry import shape

from app.main import app
from app.tests.helpers import create_user, force_status, make_task

OUT = Path("/tmp/acceptance_b1")
OUT.mkdir(parents=True, exist_ok=True)

failures: list[str] = []


def check(cond: bool, msg: str) -> None:
    if not cond:
        failures.append(msg)


def check_auth() -> None:
    c = TestClient(app)
    expect = {"admin": "admin", "surveyor1": "surveyor", "reviewer1": "reviewer"}
    passwd = {"admin": "admin123", "surveyor1": "123456", "reviewer1": "123456"}
    for username, role in expect.items():
        r = c.post("/api/v1/auth/login", json={"username": username, "password": passwd[username]})
        check(r.status_code == 200, f"{username} 登录应 200，实际 {r.status_code} {r.text[:120]}")
        if r.status_code == 200:
            body = r.json()
            check(body["user"]["role"] == role, f"{username} 角色应为 {role}，实际 {body['user']['role']}")
            check(body["expires_in"] == 86400, f"{username} expires_in 应为 86400，实际 {body['expires_in']}")
            check(bool(body.get("refresh_token")), f"{username} 缺 refresh_token")

    r = c.post("/api/v1/auth/login", json={"username": "admin", "password": "wrong"})
    check(r.status_code == 401, f"错密码应 401，实际 {r.status_code}")
    if r.status_code == 401:
        check(r.json().get("code") == "AUTH_INVALID_CREDENTIALS", f"错密码错误码不对: {r.json()}")

    r = c.get("/api/v1/health")
    check(r.status_code == 200, f"健康检查应 200，实际 {r.status_code}")
    print("[A] 种子账号登录 / 错密码错误码 / 健康检查 通过")


def check_exports() -> None:
    client = TestClient(app)
    admin = create_user("admin", "b1_acceptance_admin")
    h = {"Authorization": f"Bearer {admin['token']}"}

    task = make_task(client, h, name="B1验收-导出")
    tid = task["id"]
    force_status(tid, "reviewing")

    square = {"type": "Polygon", "coordinates": [[
        [120.000, 30.000], [120.004, 30.000], [120.004, 30.004], [120.000, 30.004], [120.000, 30.000],
    ]]}
    tri = {"type": "Polygon", "coordinates": [[
        [120.004, 30.000], [120.008, 30.000], [120.006, 30.004], [120.004, 30.000],
    ]]}

    ver = 0
    for cls, geom in ((2, square), (4, tri)):
        r = client.post(f"/api/v1/tasks/{tid}/polygons",
                        json={"base_version": ver, "class_id": cls, "geometry": geom}, headers=h)
        check(r.status_code == 201, f"建多边形应 201，实际 {r.status_code} {r.text[:200]}")
        if r.status_code == 201:
            ver = r.json()["version"]

    # ---- GeoJSON
    r = client.get(f"/api/v1/tasks/{tid}/export", params={"format": "geojson"}, headers=h)
    check(r.status_code == 200, f"geojson 应 200，实际 {r.status_code}")
    cd = r.headers.get("content-disposition", "")
    raw = r.content
    (OUT / "export.geojson").write_bytes(raw)
    gj = json.loads(raw)
    feats = gj["features"]
    want = sorted(["poly_id", "cls_id", "cls_name", "conf", "source",
                   "area_m2", "area_mu", "version", "mod_by", "mod_at"])
    check(sorted(feats[0]["properties"]) == want, f"geojson 属性名不对: {sorted(feats[0]['properties'])}")
    check(feats[0]["properties"]["cls_name"] in ("建筑", "水体"),
          f"cls_name 应为中文类名，实际 {feats[0]['properties']['cls_name']}")
    check("filename*=UTF-8''" in cd, f"Content-Disposition 不是 RFC5987: {cd}")
    for f in feats:
        shape(f["geometry"])
    gdf = gpd.read_file(OUT / "export.geojson")
    check(len(gdf) == len(feats), "geojson 回读要素数不一致")
    print(f"[B] geojson: {len(gdf)} features, crs={gdf.crs}, cls_name={sorted(gdf['cls_name'].unique())}")

    # ---- Shapefile
    r = client.get(f"/api/v1/tasks/{tid}/export", params={"format": "shapefile"}, headers=h)
    check(r.status_code == 200, f"shapefile 应 200，实际 {r.status_code}")
    check(r.headers.get("content-type") == "application/zip",
          f"shapefile content-type 应为 application/zip，实际 {r.headers.get('content-type')}")
    zbytes = r.content
    z = zipfile.ZipFile(io.BytesIO(zbytes))
    names = z.namelist()
    exts = {Path(n).suffix.lower() for n in names}
    for want_ext in (".shp", ".shx", ".dbf", ".prj", ".cpg"):
        check(want_ext in exts, f"shapefile 缺 {want_ext}")
    cpg = z.read([n for n in names if n.lower().endswith(".cpg")][0])
    check(cpg.strip() == b"UTF-8", f".cpg 内容应为 UTF-8，实际 {cpg!r}")
    z.extractall(OUT / "shp")
    shp = next((OUT / "shp").glob("*.shp"))
    info = pyogrio.read_info(shp)
    check(int(info["features"]) == len(feats), "shp 要素数与 geojson 不一致")
    shp_gdf = gpd.read_file(shp)
    check(set(shp_gdf["cls_name"]) == {"建筑", "水体"}, f"shp 回读类名不对: {set(shp_gdf['cls_name'])}")
    print(f"[C] shapefile: files={sorted(exts)} features={info['features']} "
          f"crs={info['crs']} cpg={cpg.strip()!r}")

    # ---- KML
    r = client.get(f"/api/v1/tasks/{tid}/export", params={"format": "kml"}, headers=h)
    check(r.status_code == 200, f"kml 应 200，实际 {r.status_code}")
    check(r.headers.get("content-type") == "application/vnd.google-earth.kml+xml",
          f"kml content-type 不对: {r.headers.get('content-type')}")
    root = ET.fromstring(r.content)
    ns = {"k": "http://www.opengis.net/kml/2.2"}
    pms = root.findall(".//k:Placemark", ns)
    names = [p.findtext("k:name", default="", namespaces=ns) for p in pms]
    check(len(pms) == len(feats), f"kml Placemark 数 {len(pms)} != {len(feats)}")
    check(any("建筑" in n or "水体" in n for n in names), f"kml name 不含中文类名: {names}")
    print(f"[D] kml: placemarks={len(pms)} names={names}")

    # ---- KML 只允许 4326
    r = client.get(f"/api/v1/tasks/{tid}/export", params={"format": "kml", "crs": "EPSG:4526"}, headers=h)
    check(r.status_code == 422, f"kml+4526 应 422，实际 {r.status_code}")
    print(f"[E] kml+4526: {r.status_code} code={r.json().get('code')}")


def main() -> int:
    check_auth()
    check_exports()
    print()
    if failures:
        print("ACCEPTANCE FAILED")
        for f in failures:
            print("  -", f)
        return 1
    print("ACCEPTANCE OK: 登录/错误码/健康检查 + geojson/shapefile/kml 回读全部符合契约")
    return 0


if __name__ == "__main__":
    sys.exit(main())
