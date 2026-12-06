"""影像上传/预览/删除（契约 12–15）。"""
from pathlib import Path

from app.tests.helpers import make_tif, make_task


def _task(client, headers, name="影像任务"):
    return make_task(client, headers, name)


def test_upload_partial_success(client, surveyor_headers, tmp_path):
    task = _task(client, surveyor_headers)
    good = make_tif(tmp_path / "good.tif", 1024, 768)
    bad = tmp_path / "notes.txt"
    bad.write_text("not a tiff", encoding="utf-8")

    with good.open("rb") as f1, bad.open("rb") as f2:
        resp = client.post(
            f"/api/v1/tasks/{task['id']}/images",
            files=[
                ("files", ("good.tif", f1, "image/tiff")),
                ("files", ("notes.txt", f2, "text/plain")),
            ],
            headers=surveyor_headers,
        )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert len(body["uploaded"]) == 1
    assert len(body["failed"]) == 1
    assert body["failed"][0]["filename"] == "notes.txt"
    assert body["failed"][0]["code"] == "IMAGE_FORMAT_INVALID"

    image = body["uploaded"][0]
    assert image["width"] == 1024 and image["height"] == 768
    assert image["crs"] and image["crs"].upper().endswith("32650")
    assert image["patches_count"] == 1
    # 契约 §2 行 39：bbox 是 [min_lng, min_lat, max_lng, max_lat]
    assert image["bbox"][0] < image["bbox"][2]
    assert image["bbox"][1] < image["bbox"][3]
    assert image["preview_url"].endswith("/preview")

    detail = client.get(f"/api/v1/tasks/{task['id']}", headers=surveyor_headers).json()
    assert detail["image_count"] == 1
    assert detail["status"] == "uploading"
    assert detail["bbox"] is not None


def test_upload_rejects_missing_crs(client, surveyor_headers, tmp_path):
    task = _task(client, surveyor_headers, "无坐标系任务")
    plain = make_tif(tmp_path / "plain.tif", 256, 256)
    # 去掉 CRS：直接覆盖成无 CRS 的 GeoTIFF
    import rasterio

    data = plain.read_bytes()
    with rasterio.open(plain) as src:
        profile = src.profile.copy()
        arr = src.read()
    profile.pop("crs", None)
    with rasterio.open(plain, "w", **profile) as dst:
        dst.write(arr)
    assert data  # 保持 byte 读取以便确认文件存在

    with plain.open("rb") as fh:
        resp = client.post(
            f"/api/v1/tasks/{task['id']}/images",
            files=[("files", ("plain.tif", fh, "image/tiff"))],
            headers=surveyor_headers,
        )
    assert resp.status_code == 201
    assert resp.json()["uploaded"] == []
    assert resp.json()["failed"][0]["code"] == "IMAGE_NO_CRS"


def test_list_images(client, surveyor_headers, tmp_path):
    task = _task(client, surveyor_headers, "列表任务")
    tif = make_tif(tmp_path / "a.tif", 512, 512)
    with tif.open("rb") as fh:
        client.post(
            f"/api/v1/tasks/{task['id']}/images",
            files=[("files", ("a.tif", fh, "image/tiff"))],
            headers=surveyor_headers,
        )
    resp = client.get(f"/api/v1/tasks/{task['id']}/images", headers=surveyor_headers)
    assert resp.status_code == 200
    assert len(resp.json()["items"]) == 1


def test_preview_png(client, surveyor_headers, tmp_path):
    task = _task(client, surveyor_headers, "预览任务")
    tif = make_tif(tmp_path / "p.tif", 512, 512)
    with tif.open("rb") as fh:
        image = client.post(
            f"/api/v1/tasks/{task['id']}/images",
            files=[("files", ("p.tif", fh, "image/tiff"))],
            headers=surveyor_headers,
        ).json()["uploaded"][0]

    resp = client.get(f"/api/v1/images/{image['id']}/preview", headers=surveyor_headers)
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "image/png"
    assert resp.content[:8] == b"\x89PNG\r\n\x1a\n"

    # 支持 ?token= 直连（地图 ImageOverlay 用）
    token = surveyor_headers["Authorization"].split()[1]
    resp2 = client.get(f"/api/v1/images/{image['id']}/preview?token={token}")
    assert resp2.status_code == 200


def test_delete_last_image_resets_pending(client, surveyor_headers, tmp_path):
    task = _task(client, surveyor_headers, "删影像任务")
    tif = make_tif(tmp_path / "d.tif", 512, 512)
    with tif.open("rb") as fh:
        image = client.post(
            f"/api/v1/tasks/{task['id']}/images",
            files=[("files", ("d.tif", fh, "image/tiff"))],
            headers=surveyor_headers,
        ).json()["uploaded"][0]

    resp = client.delete(f"/api/v1/images/{image['id']}", headers=surveyor_headers)
    assert resp.status_code == 204
    detail = client.get(f"/api/v1/tasks/{task['id']}", headers=surveyor_headers).json()
    assert detail["status"] == "pending"
    assert detail["image_count"] == 0
    assert detail["bbox"] is None


def test_image_limit(client, surveyor_headers, tmp_path, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "MAX_IMAGES_PER_TASK", 1)
    task = _task(client, surveyor_headers, "超限任务")
    tif = make_tif(tmp_path / "x.tif", 256, 256)
    with tif.open("rb") as fh:
        client.post(
            f"/api/v1/tasks/{task['id']}/images",
            files=[("files", ("x.tif", fh, "image/tiff"))],
            headers=surveyor_headers,
        )
    with tif.open("rb") as fh:
        resp = client.post(
            f"/api/v1/tasks/{task['id']}/images",
            files=[("files", ("y.tif", fh, "image/tiff"))],
            headers=surveyor_headers,
        )
    assert resp.status_code == 400
    assert resp.json()["code"] == "IMAGE_LIMIT_EXCEEDED"
