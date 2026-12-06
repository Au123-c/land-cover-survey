"""面积统计（契约 27）。"""
from app.tests.helpers import SQUARE, force_status, make_task


def _task_with_polygon(client, headers, class_id=2, name="统计任务"):
    task = make_task(client, headers, name)
    force_status(task["id"], "reviewing")
    client.post(
        f"/api/v1/tasks/{task['id']}/polygons",
        json={"base_version": 0, "class_id": class_id, "geometry": SQUARE},
        headers=headers,
    )
    return task


def test_stats_returns_seven_classes(client, surveyor_headers):
    task = _task_with_polygon(client, surveyor_headers)
    resp = client.get(f"/api/v1/tasks/{task['id']}/stats", headers=surveyor_headers)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["scope"] == "task"
    assert len(body["items"]) == 7
    assert [i["class_id"] for i in body["items"]] == [1, 2, 3, 4, 5, 6, 7]

    building = next(i for i in body["items"] if i["class_id"] == 2)
    assert building["polygon_count"] == 1
    assert building["area_m2"] > 0
    assert abs(building["area_mu"] - building["area_m2"] / 666.6667) < 1

    empty = next(i for i in body["items"] if i["class_id"] == 4)
    assert empty["area_m2"] == 0
    assert empty["polygon_count"] == 0

    ratio_sum = sum(i["ratio"] for i in body["items"])
    assert abs(ratio_sum - 1) < 0.01
    assert abs(body["total_area_m2"] - building["area_m2"]) < 1


def test_stats_bbox_scope(client, surveyor_headers):
    task = _task_with_polygon(client, surveyor_headers, name="统计bbox")
    inside = "120.0,30.0,120.02,30.02"
    resp = client.get(
        f"/api/v1/tasks/{task['id']}/stats?bbox={inside}", headers=surveyor_headers
    )
    assert resp.status_code == 200
    assert resp.json()["scope"] == "bbox"
    assert next(i for i in resp.json()["items"] if i["class_id"] == 2)["area_m2"] > 0

    outside = "121.0,31.0,121.01,31.01"
    resp2 = client.get(
        f"/api/v1/tasks/{task['id']}/stats?bbox={outside}", headers=surveyor_headers
    )
    assert resp2.status_code == 200
    assert resp2.json()["total_area_m2"] == 0


def test_stats_bbox_and_ids_conflict(client, surveyor_headers):
    task = _task_with_polygon(client, surveyor_headers, name="统计冲突")
    resp = client.get(
        f"/api/v1/tasks/{task['id']}/stats?bbox=120,30,121,31&ids=00000000-0000-0000-0000-000000000001",
        headers=surveyor_headers,
    )
    assert resp.status_code == 422
    assert resp.json()["code"] == "VALIDATION_ERROR"


def test_stats_requires_result_state(client, surveyor_headers):
    task = make_task(client, surveyor_headers, "还没结果的统计")
    resp = client.get(f"/api/v1/tasks/{task['id']}/stats", headers=surveyor_headers)
    assert resp.status_code == 409
    assert resp.json()["code"] == "TASK_STATE_INVALID"
