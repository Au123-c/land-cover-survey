"""推理流水线编排（契约 16–19）。"""
from app.tests.helpers import force_status, make_task, make_tif


def test_progress_when_never_started(client, surveyor_headers):
    task = make_task(client, surveyor_headers, "没推理过")
    force_status(task["id"], "uploading")
    resp = client.get(f"/api/v1/tasks/{task['id']}/progress", headers=surveyor_headers)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] is None          # 契约：从未推理 → status=null
    assert body["percent"] == 0
    assert body["images"] == []


def test_start_without_images(client, surveyor_headers):
    task = make_task(client, surveyor_headers, "空任务推理")
    force_status(task["id"], "uploading")
    resp = client.post(f"/api/v1/tasks/{task['id']}/infer", json={}, headers=surveyor_headers)
    assert resp.status_code == 409
    assert resp.json()["code"] == "TASK_STATE_INVALID"


def test_start_returns_202_immediately(client, surveyor_headers, tmp_path, monkeypatch):
    monkeypatch.setattr(
        "app.services.inference_service.enqueue", lambda task_id, batch_id: None
    )
    task = make_task(client, surveyor_headers, "开始推理")
    tif = make_tif(tmp_path / "inf.tif", 1024, 1024)
    with tif.open("rb") as fh:
        client.post(
            f"/api/v1/tasks/{task['id']}/images",
            files=[("files", ("inf.tif", fh, "image/tiff"))],
            headers=surveyor_headers,
        )

    resp = client.post(f"/api/v1/tasks/{task['id']}/infer", json={}, headers=surveyor_headers)
    assert resp.status_code == 202, resp.text
    body = resp.json()
    assert body["task_id"] == task["id"]
    assert len(body["inference_ids"]) == 1
    assert body["patches_total"] == 1          # 1024x1024 → 1 个 patch

    detail = client.get(f"/api/v1/tasks/{task['id']}", headers=surveyor_headers).json()
    assert detail["status"] == "inferring"

    progress = client.get(
        f"/api/v1/tasks/{task['id']}/progress", headers=surveyor_headers
    ).json()
    assert progress["status"] == "queued"
    assert progress["percent"] == 0
    assert progress["patches_total"] == 1
    assert progress["patches_done"] == 0
    assert progress["images"][0]["patches_total"] == 1


def test_cancel_requires_inferring(client, surveyor_headers):
    task = make_task(client, surveyor_headers, "取消不了的任务")
    resp = client.post(f"/api/v1/tasks/{task['id']}/cancel", headers=surveyor_headers)
    assert resp.status_code == 409
    assert resp.json()["code"] == "TASK_STATE_INVALID"


def test_cancel_returns_task(client, surveyor_headers, tmp_path, monkeypatch):
    monkeypatch.setattr(
        "app.services.inference_service.enqueue", lambda task_id, batch_id: None
    )
    task = make_task(client, surveyor_headers, "可以取消的任务")
    tif = make_tif(tmp_path / "c.tif", 512, 512)
    with tif.open("rb") as fh:
        client.post(
            f"/api/v1/tasks/{task['id']}/images",
            files=[("files", ("c.tif", fh, "image/tiff"))],
            headers=surveyor_headers,
        )
    client.post(f"/api/v1/tasks/{task['id']}/infer", json={}, headers=surveyor_headers)

    resp = client.post(f"/api/v1/tasks/{task['id']}/cancel", headers=surveyor_headers)
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "uploading"     # 取消回到可上传态

    progress = client.get(
        f"/api/v1/tasks/{task['id']}/progress", headers=surveyor_headers
    ).json()
    assert progress["status"] == "cancelled"
