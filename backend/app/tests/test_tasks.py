"""任务与审核（契约 5–11）。"""
from app.tests.helpers import make_task


def test_create_task(client, surveyor_headers):
    task = make_task(client, surveyor_headers, "任务甲", description="描述", assignee="小王")
    assert task["status"] == "pending"
    assert task["current_version"] == 0
    assert task["owner"]["username"] == "surveyor_test"
    assert task["image_count"] == 0
    assert task["bbox"] is None


def test_create_duplicate_name(client, surveyor_headers):
    make_task(client, surveyor_headers, "重名任务")
    resp = client.post(
        "/api/v1/tasks", json={"name": "重名任务"}, headers=surveyor_headers
    )
    assert resp.status_code == 409
    assert resp.json()["code"] == "TASK_NAME_DUPLICATED"


def test_create_empty_name(client, surveyor_headers):
    resp = client.post("/api/v1/tasks", json={"name": "   "}, headers=surveyor_headers)
    assert resp.status_code == 422
    assert resp.json()["code"] == "VALIDATION_ERROR"


def test_list_only_own_tasks(client, surveyor_headers, reviewer_headers):
    make_task(client, surveyor_headers, "我的任务")
    make_task(client, reviewer_headers, "别人的任务")
    resp = client.get("/api/v1/tasks", headers=surveyor_headers)
    assert resp.status_code == 200
    names = [t["name"] for t in resp.json()["items"]]
    assert names == ["我的任务"]
    # reviewer 能看到全部
    resp2 = client.get("/api/v1/tasks", headers=reviewer_headers)
    assert len(resp2.json()["items"]) == 2


def test_list_filters(client, surveyor_headers):
    make_task(client, surveyor_headers, "农田调查")
    make_task(client, surveyor_headers, "道路调查")
    resp = client.get("/api/v1/tasks?keyword=农田", headers=surveyor_headers)
    assert [t["name"] for t in resp.json()["items"]] == ["农田调查"]
    resp2 = client.get("/api/v1/tasks?status=pending", headers=surveyor_headers)
    assert len(resp2.json()["items"]) == 2
    resp3 = client.get("/api/v1/tasks?status=done", headers=surveyor_headers)
    assert resp3.json()["items"] == []


def test_get_other_users_task_404(client, surveyor_headers, other_surveyor_headers):
    task = make_task(client, surveyor_headers, "私密任务")
    resp = client.get(f"/api/v1/tasks/{task['id']}", headers=other_surveyor_headers)
    assert resp.status_code == 404
    assert resp.json()["code"] == "NOT_FOUND"


def test_patch_task(client, surveyor_headers):
    task = make_task(client, surveyor_headers, "待改任务")
    resp = client.patch(
        f"/api/v1/tasks/{task['id']}",
        json={"name": "改完的任务", "description": "新描述"},
        headers=surveyor_headers,
    )
    assert resp.status_code == 200
    assert resp.json()["name"] == "改完的任务"
    assert resp.json()["description"] == "新描述"


def test_patch_cannot_change_status(client, surveyor_headers):
    task = make_task(client, surveyor_headers, "状态任务")
    resp = client.patch(
        f"/api/v1/tasks/{task['id']}", json={"status": "done"}, headers=surveyor_headers
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "pending"     # status 被忽略


def test_delete_task(client, surveyor_headers):
    task = make_task(client, surveyor_headers, "删掉的任务")
    resp = client.delete(f"/api/v1/tasks/{task['id']}", headers=surveyor_headers)
    assert resp.status_code == 204
    assert client.get(f"/api/v1/tasks/{task['id']}", headers=surveyor_headers).status_code == 404


def test_delete_other_users_task_forbidden(client, surveyor_headers, other_surveyor_headers):
    task = make_task(client, surveyor_headers, "不能删的任务")
    resp = client.delete(f"/api/v1/tasks/{task['id']}", headers=other_surveyor_headers)
    assert resp.status_code == 404


def test_submit_requires_reviewing(client, surveyor_headers):
    task = make_task(client, surveyor_headers, "提交任务")
    resp = client.post(f"/api/v1/tasks/{task['id']}/submit", json={}, headers=surveyor_headers)
    assert resp.status_code == 409
    assert resp.json()["code"] == "TASK_STATE_INVALID"


def test_submit_and_approve(client, surveyor_headers, reviewer_headers):
    from app.tests.helpers import force_status

    task = make_task(client, surveyor_headers, "审核任务")
    force_status(task["id"], "reviewing")

    resp = client.post(
        f"/api/v1/tasks/{task['id']}/submit", json={}, headers=surveyor_headers
    )
    assert resp.status_code == 200
    assert resp.json()["last_review"]["action"] == "submit"
    assert resp.json()["current_version"] == 0      # 审核不产生新版本

    resp2 = client.post(
        f"/api/v1/tasks/{task['id']}/review",
        json={"action": "approve", "comment": "没问题"},
        headers=reviewer_headers,
    )
    assert resp2.status_code == 200
    assert resp2.json()["status"] == "done"
    assert resp2.json()["last_review"]["action"] == "approve"


def test_reject_requires_comment(client, surveyor_headers, reviewer_headers):
    from app.tests.helpers import force_status

    task = make_task(client, surveyor_headers, "驳回任务")
    force_status(task["id"], "reviewing")
    resp = client.post(
        f"/api/v1/tasks/{task['id']}/review",
        json={"action": "reject"},
        headers=reviewer_headers,
    )
    assert resp.status_code == 422
    assert resp.json()["code"] == "VALIDATION_ERROR"

    resp2 = client.post(
        f"/api/v1/tasks/{task['id']}/review",
        json={"action": "reject", "comment": "边界画错了"},
        headers=reviewer_headers,
    )
    assert resp2.status_code == 200
    assert resp2.json()["status"] == "reviewing"     # 驳回不改变状态


def test_review_forbidden_for_surveyor(client, surveyor_headers):
    from app.tests.helpers import force_status

    task = make_task(client, surveyor_headers, "越权审核")
    force_status(task["id"], "reviewing")
    resp = client.post(
        f"/api/v1/tasks/{task['id']}/review",
        json={"action": "approve"},
        headers=surveyor_headers,
    )
    assert resp.status_code == 403
    assert resp.json()["code"] == "FORBIDDEN"
