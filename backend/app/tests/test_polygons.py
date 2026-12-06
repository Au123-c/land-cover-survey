"""多边形与版本（契约 20–26）。"""
from app.tests.helpers import SQUARE, force_status, make_task

BOWTIE = {
    "type": "Polygon",
    "coordinates": [
        [
            [120.0, 30.0],
            [120.01, 30.01],
            [120.01, 30.0],
            [120.0, 30.01],
            [120.0, 30.0],
        ]
    ],
}


def _reviewing_task(client, headers, name="多边形任务"):
    task = make_task(client, headers, name)
    force_status(task["id"], "reviewing")
    return task


def test_create_polygon_v1(client, surveyor_headers):
    task = _reviewing_task(client, surveyor_headers)
    resp = client.post(
        f"/api/v1/tasks/{task['id']}/polygons",
        json={"base_version": 0, "class_id": 2, "geometry": SQUARE, "reason": "补画建筑"},
        headers=surveyor_headers,
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["version"] == 1
    assert body["feature"]["properties"]["class_id"] == 2
    assert body["feature"]["properties"]["source"] == "manual"
    assert body["feature"]["properties"]["area_m2"] > 0
    assert len(body["affected_ids"]) == 1


def test_second_write_same_feature_keeps_history(client, surveyor_headers):
    task = _reviewing_task(client, surveyor_headers)
    created = client.post(
        f"/api/v1/tasks/{task['id']}/polygons",
        json={"base_version": 0, "class_id": 2, "geometry": SQUARE},
        headers=surveyor_headers,
    ).json()
    fid = created["feature"]["id"]
    v1 = created["version"]

    resp = client.patch(
        f"/api/v1/polygons/{fid}",
        json={"base_version": v1, "class_id": 4},
        headers=surveyor_headers,
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["version"] == v1 + 1
    assert resp.json()["feature"]["properties"]["class_id"] == 4
    assert resp.json()["feature"]["properties"]["updated_in_version"] == v1 + 1

    # 旧版本仍然能查到原类别
    old = client.get(
        f"/api/v1/tasks/{task['id']}/polygons?version={v1}", headers=surveyor_headers
    ).json()
    assert old["features"][0]["properties"]["class_id"] == 2

    # 当前版本只有一个图斑
    now = client.get(f"/api/v1/tasks/{task['id']}/polygons", headers=surveyor_headers).json()
    assert len(now["features"]) == 1
    assert now["features"][0]["properties"]["class_id"] == 4


def test_stale_base_version_conflict(client, surveyor_headers):
    task = _reviewing_task(client, surveyor_headers)
    client.post(
        f"/api/v1/tasks/{task['id']}/polygons",
        json={"base_version": 0, "class_id": 2, "geometry": SQUARE},
        headers=surveyor_headers,
    )
    resp = client.post(
        f"/api/v1/tasks/{task['id']}/polygons",
        json={"base_version": 0, "class_id": 3, "geometry": SQUARE},
        headers=surveyor_headers,
    )
    assert resp.status_code == 409
    assert resp.json()["code"] == "VERSION_CONFLICT"


def test_invalid_class_rejected(client, surveyor_headers):
    task = _reviewing_task(client, surveyor_headers)
    for bad in (0, 8, 9):
        resp = client.post(
            f"/api/v1/tasks/{task['id']}/polygons",
            json={"base_version": 0, "class_id": bad, "geometry": SQUARE},
            headers=surveyor_headers,
        )
        assert resp.status_code == 422, f"class_id={bad} 应被拒绝"
        assert resp.json()["code"] == "VALIDATION_ERROR"


def test_self_intersection_rejected(client, surveyor_headers):
    task = _reviewing_task(client, surveyor_headers)
    resp = client.post(
        f"/api/v1/tasks/{task['id']}/polygons",
        json={"base_version": 0, "class_id": 2, "geometry": BOWTIE},
        headers=surveyor_headers,
    )
    assert resp.status_code == 422
    assert resp.json()["code"] == "GEOMETRY_INVALID"


def test_lat_lng_swapped_rejected(client, surveyor_headers):
    task = _reviewing_task(client, surveyor_headers)
    swapped = {
        "type": "Polygon",
        "coordinates": [[[30.0, 120.0], [30.01, 120.0], [30.01, 120.01], [30.0, 120.01], [30.0, 120.0]]],
    }
    resp = client.post(
        f"/api/v1/tasks/{task['id']}/polygons",
        json={"base_version": 0, "class_id": 2, "geometry": swapped},
        headers=surveyor_headers,
    )
    assert resp.status_code == 422


def test_delete_polygon(client, surveyor_headers):
    task = _reviewing_task(client, surveyor_headers)
    created = client.post(
        f"/api/v1/tasks/{task['id']}/polygons",
        json={"base_version": 0, "class_id": 6, "geometry": SQUARE},
        headers=surveyor_headers,
    ).json()
    fid = created["feature"]["id"]

    resp = client.delete(
        f"/api/v1/polygons/{fid}?base_version={created['version']}&reason=画错了",
        headers=surveyor_headers,
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["deleted_id"] == fid

    now = client.get(f"/api/v1/tasks/{task['id']}/polygons", headers=surveyor_headers).json()
    assert now["features"] == []


def test_polygon_requires_reviewing_state(client, surveyor_headers):
    task = make_task(client, surveyor_headers, "还在上传")
    resp = client.post(
        f"/api/v1/tasks/{task['id']}/polygons",
        json={"base_version": 0, "class_id": 2, "geometry": SQUARE},
        headers=surveyor_headers,
    )
    assert resp.status_code == 409
    assert resp.json()["code"] == "TASK_STATE_INVALID"


def test_versions_list_and_restore(client, surveyor_headers):
    task = _reviewing_task(client, surveyor_headers)
    created = client.post(
        f"/api/v1/tasks/{task['id']}/polygons",
        json={"base_version": 0, "class_id": 2, "geometry": SQUARE},
        headers=surveyor_headers,
    ).json()
    fid = created["feature"]["id"]
    client.patch(
        f"/api/v1/polygons/{fid}",
        json={"base_version": created["version"], "class_id": 7},
        headers=surveyor_headers,
    )

    versions = client.get(f"/api/v1/tasks/{task['id']}/versions", headers=surveyor_headers)
    assert versions.status_code == 200, versions.text
    nums = [v["version"] for v in versions.json()["items"]]
    assert 1 in nums and 2 in nums
    first = next(v for v in versions.json()["items"] if v["version"] == 1)
    assert first["polygon_count"] == 1
    assert first["change_type"] == "create"

    restored = client.post(
        f"/api/v1/tasks/{task['id']}/versions/1/restore",
        json={"base_version": 2, "reason": "回到第一版"},
        headers=surveyor_headers,
    )
    assert restored.status_code == 200, restored.text
    assert restored.json()["version"] == 3

    now = client.get(f"/api/v1/tasks/{task['id']}/polygons", headers=surveyor_headers).json()
    assert now["features"][0]["properties"]["class_id"] == 2


def test_get_specific_version(client, surveyor_headers):
    task = _reviewing_task(client, surveyor_headers)
    client.post(
        f"/api/v1/tasks/{task['id']}/polygons",
        json={"base_version": 0, "class_id": 5, "geometry": SQUARE},
        headers=surveyor_headers,
    )
    resp = client.get(f"/api/v1/tasks/{task['id']}/versions/1", headers=surveyor_headers)
    assert resp.status_code == 200
    assert resp.json()["version"] == 1
    assert len(resp.json()["features"]) == 1
