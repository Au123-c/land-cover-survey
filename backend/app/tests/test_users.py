"""用户管理（契约 31–32）。"""
from app.tests.helpers import create_user


def test_list_users_admin_only(client, admin_headers, surveyor_headers):
    resp = client.get("/api/v1/users", headers=admin_headers)
    assert resp.status_code == 200
    names = [u["username"] for u in resp.json()["items"]]
    assert "admin_test" in names

    denied = client.get("/api/v1/users", headers=surveyor_headers)
    assert denied.status_code == 403
    assert denied.json()["code"] == "FORBIDDEN"


def test_patch_user_role(client, admin_headers):
    user = create_user("surveyor", "promote_me")
    resp = client.patch(
        f"/api/v1/users/{user['id']}", json={"role": "reviewer"}, headers=admin_headers
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["role"] == "reviewer"


def test_disable_other_user(client, admin_headers):
    user = create_user("surveyor", "disable_me")
    resp = client.patch(
        f"/api/v1/users/{user['id']}", json={"is_active": False}, headers=admin_headers
    )
    assert resp.status_code == 200
    assert resp.json()["is_active"] is False

    # 停用后不能再登录
    login = client.post(
        "/api/v1/auth/login", json={"username": "disable_me", "password": "123456"}
    )
    assert login.status_code == 401
    assert "停用" in login.json()["message"]


def test_cannot_disable_self(client, admin_headers):
    me = client.get("/api/v1/auth/me", headers=admin_headers).json()
    resp = client.patch(
        f"/api/v1/users/{me['id']}", json={"is_active": False}, headers=admin_headers
    )
    assert resp.status_code == 422
    assert resp.json()["code"] == "VALIDATION_ERROR"


def test_patch_user_not_found(client, admin_headers):
    resp = client.patch(
        "/api/v1/users/00000000-0000-0000-0000-0000000000ff",
        json={"role": "reviewer"},
        headers=admin_headers,
    )
    assert resp.status_code == 404
