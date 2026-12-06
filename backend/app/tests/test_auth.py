"""认证接口（契约 1–4）。"""
from app.tests.helpers import make_user


def test_login_ok(client, admin_headers):
    resp = client.post(
        "/api/v1/auth/login", json={"username": "admin_test", "password": "123456"}
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == 86400
    assert body["user"]["username"] == "admin_test"
    assert body["user"]["role"] == "admin"
    assert body["user"]["is_active"] is True


def test_login_wrong_password(client, admin_headers):
    resp = client.post(
        "/api/v1/auth/login", json={"username": "admin_test", "password": "bad"}
    )
    assert resp.status_code == 401
    assert resp.json()["code"] == "AUTH_INVALID_CREDENTIALS"


def test_login_unknown_user_same_error(client, admin_headers):
    resp = client.post(
        "/api/v1/auth/login", json={"username": "nobody", "password": "123456"}
    )
    assert resp.status_code == 401
    assert resp.json()["code"] == "AUTH_INVALID_CREDENTIALS"


def test_me(client, surveyor_headers):
    resp = client.get("/api/v1/auth/me", headers=surveyor_headers)
    assert resp.status_code == 200
    assert resp.json()["username"] == "surveyor_test"


def test_me_without_token(client):
    resp = client.get("/api/v1/auth/me")
    assert resp.status_code == 401
    assert resp.json()["code"] == "AUTH_TOKEN_INVALID"


def test_refresh(client, surveyor_headers):
    login = client.post(
        "/api/v1/auth/login", json={"username": "surveyor_test", "password": "123456"}
    ).json()
    resp = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": login["refresh_token"]}
    )
    assert resp.status_code == 200
    assert resp.json()["access_token"]


def test_register_and_duplicate(client, admin_headers):
    body = {"username": "newbie", "password": "secret1", "display_name": "新人"}
    resp = client.post("/api/v1/auth/register", json=body)
    assert resp.status_code == 201, resp.text
    assert resp.json()["role"] == "surveyor"        # 注册不能自选角色

    resp2 = client.post("/api/v1/auth/register", json=body)
    assert resp2.status_code == 409
    assert resp2.json()["code"] == "USERNAME_TAKEN"


def test_register_short_password(client):
    resp = client.post(
        "/api/v1/auth/register", json={"username": "shorty", "password": "123"}
    )
    assert resp.status_code == 422
    assert resp.json()["code"] == "VALIDATION_ERROR"
