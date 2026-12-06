"""测试公用的构造工具（无 pytest 夹具，可被 conftest 和用例同时导入）。"""
from pathlib import Path

SQUARE = {
    "type": "Polygon",
    "coordinates": [
        [
            [120.0, 30.0],
            [120.01, 30.0],
            [120.01, 30.01],
            [120.0, 30.01],
            [120.0, 30.0],
        ]
    ],
}


def create_user(role: str, username: str) -> dict:
    """建一个用户（幂等），返回 id/username/role/token。"""
    from app.db.database import SessionLocal
    from app.db.models import User
    from app.security import create_token, hash_password

    with SessionLocal() as s:
        user = s.query(User).filter(User.username == username).one_or_none()
        if user is None:
            user = User(
                username=username,
                password_hash=hash_password("123456"),
                display_name=username,
                role=role,
                is_active=True,
            )
            s.add(user)
            s.commit()
            s.refresh(user)
        return {
            "id": str(user.id),
            "username": user.username,
            "role": user.role,
            "token": create_token(user.id, user.role, "access"),
        }


def make_user(role: str, username: str) -> str:
    """建一个用户（幂等）并返回 access token。"""
    return create_user(role, username)["token"]


def make_task(client, headers, name="测试任务", **kw):
    resp = client.post("/api/v1/tasks", json={"name": name, **kw}, headers=headers)
    assert resp.status_code == 201, resp.text
    return resp.json()


def make_tif(path: Path, width: int = 2048, height: int = 1536) -> Path:
    """造一张 30m 分辨率、EPSG:32650 的假影像（真实大小，能被 rasterio 读）。"""
    import numpy as np
    import rasterio
    from rasterio.transform import from_origin

    path.parent.mkdir(parents=True, exist_ok=True)
    transform = from_origin(500000, 3400000, 30, 30)
    data = np.random.default_rng(0).integers(0, 255, (3, height, width), dtype=np.uint8)
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=width,
        height=height,
        count=3,
        dtype="uint8",
        crs="EPSG:32650",
        transform=transform,
    ) as ds:
        ds.write(data)
    return path


def upload_image(client, headers, task_id, path: Path):
    with path.open("rb") as fh:
        return client.post(
            f"/api/v1/tasks/{task_id}/images",
            files=[("files", (path.name, fh, "image/tiff"))],
            headers=headers,
        )


def force_status(task_id: str, status: str) -> None:
    """跳过推理直接进入 reviewing，方便测多边形/统计/导出。"""
    from app.db.database import SessionLocal
    from app.db.models import Task

    with SessionLocal() as s:
        task = s.get(Task, task_id)
        task.status = status
        s.commit()
