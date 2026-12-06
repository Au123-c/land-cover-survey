"""导出（契约 28）与报告占位（29–30）。"""
import io
import json
import zipfile

from app.tests.helpers import SQUARE, force_status, make_task


def _task_with_polygon(client, headers, name="导出任务"):
    task = make_task(client, headers, name)
    force_status(task["id"], "reviewing")
    client.post(
        f"/api/v1/tasks/{task['id']}/polygons",
        json={"base_version": 0, "class_id": 2, "geometry": SQUARE},
        headers=headers,
    )
    return task


def test_export_geojson(client, surveyor_headers):
    task = _task_with_polygon(client, surveyor_headers)
    resp = client.get(f"/api/v1/tasks/{task['id']}/export", headers=surveyor_headers)
    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"].startswith("application/geo+json")
    assert "filename*=" in resp.headers["content-disposition"]

    data = json.loads(resp.content)
    assert data["type"] == "FeatureCollection"
    assert len(data["features"]) == 1
    props = data["features"][0]["properties"]
    assert props["cls_id"] == 2
    assert props["cls_name"] == "建筑"
    assert props["poly_id"]
    assert props["area_m2"] > 0
    assert sorted(props.keys()) == sorted(
        [
            "poly_id",
            "cls_id",
            "cls_name",
            "conf",
            "source",
            "area_m2",
            "area_mu",
            "version",
            "mod_by",
            "mod_at",
        ]
    )


def test_export_kml(client, surveyor_headers):
    task = _task_with_polygon(client, surveyor_headers, "kml任务")
    resp = client.get(
        f"/api/v1/tasks/{task['id']}/export?format=kml", headers=surveyor_headers
    )
    assert resp.status_code == 200, resp.text
    assert "kml" in resp.headers["content-type"]
    text = resp.content.decode("utf-8")
    assert "<Placemark>" in text
    assert "建筑" in text


def test_export_kml_rejects_4526(client, surveyor_headers):
    task = _task_with_polygon(client, surveyor_headers, "kml投影任务")
    resp = client.get(
        f"/api/v1/tasks/{task['id']}/export?format=kml&crs=EPSG:4526",
        headers=surveyor_headers,
    )
    assert resp.status_code == 422
    assert resp.json()["code"] == "VALIDATION_ERROR"


def test_export_shapefile_zip(client, surveyor_headers):
    task = _task_with_polygon(client, surveyor_headers, "shp任务")
    resp = client.get(
        f"/api/v1/tasks/{task['id']}/export?format=shapefile", headers=surveyor_headers
    )
    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"] == "application/zip"
    with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
        names = zf.namelist()
        assert any(n.endswith(".shp") for n in names)
        assert any(n.endswith(".prj") for n in names)
        cpg = next(n for n in names if n.endswith(".cpg"))
        assert b"UTF-8" in zf.read(cpg)


def test_export_keeps_utf8_filename(client, surveyor_headers):
    task = _task_with_polygon(client, surveyor_headers, "中文任务名")
    resp = client.get(f"/api/v1/tasks/{task['id']}/export", headers=surveyor_headers)
    disposition = resp.headers["content-disposition"]
    assert "filename*=UTF-8''" in disposition
    assert "%E4%B8%AD%E6%96%87" in disposition       # "中文" 的 URL 编码


def test_report_not_ready_yet(client, surveyor_headers, monkeypatch):
    """报告是异步任务；这里只验证 202 + 查询未完成时的 JSON 形态。"""
    task = _task_with_polygon(client, surveyor_headers, "报告任务")
    monkeypatch.setattr(
        "app.tasks.report_task.generate_report",
        type("T", (), {"delay": staticmethod(lambda *a, **k: None)}),
    )
    resp = client.post(
        f"/api/v1/tasks/{task['id']}/report", json={"version": 1}, headers=surveyor_headers
    )
    assert resp.status_code == 202, resp.text
    report = resp.json()
    assert report["status"] == "pending"
    assert report["version"] == 1

    again = client.get(
        f"/api/v1/tasks/{task['id']}/report/{report['id']}", headers=surveyor_headers
    )
    assert again.status_code == 200
    assert again.json()["status"] == "pending"
    assert again.json()["download_url"] is None
