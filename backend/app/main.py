"""FastAPI 入口。

要点：
- 统一错误体 {code, message, details}（errors.register_handlers）
- WebSocket 进度：每秒查一次库，变了就推（不转发 Redis，见 guide §4.5）
"""
import logging

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select

from app.config import settings
from app.db.database import SessionLocal
from app.db.models import Task
from app.errors import register_handlers
from app.routers import (
    auth,
    exports,
    images,
    inference,
    internal,
    polygons,
    stats,
    tasks,
    users,
    versions,
)
from app.security import decode_token
from app.services import inference_service

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")

app = FastAPI(
    title="LAI-LCS 低空航拍城乡地表覆盖智能调查与编辑系统",
    version="1.0.0",
    description="课设 v1.0 后端，接口契约见 docs/00-api-contract.md",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS or ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

register_handlers(app)

for module in (
    auth,
    tasks,
    images,
    inference,
    polygons,
    versions,
    stats,
    exports,
    users,
):
    app.include_router(module.router, prefix=settings.API_PREFIX)

# 内部回调不挂 /api/v1：契约 §5 的地址就是 POST /internal/infer/{id}/done，
# 只有 inference 容器调，靠 X-Internal-Token 认证，不属于对外 API。
app.include_router(internal.router)


@app.on_event("startup")
def on_startup() -> None:
    settings.ensure_dirs()


@app.get(f"{settings.API_PREFIX}/health", tags=["system"], summary="健康检查")
def health():
    return {"status": "ok", "service": "backend", "version": app.version}


@app.websocket(f"{settings.API_PREFIX}/ws/tasks/{{task_id}}/progress")
async def ws_progress(websocket: WebSocket, task_id: str, token: str | None = None):
    await websocket.accept()
    db = SessionLocal()
    try:
        # 先认证：浏览器 WebSocket 不能带自定义头，token 走 query
        if not token:
            await websocket.close(code=4401, reason="缺少 token")
            return
        try:
            payload = decode_token(token, expected_type="access")
        except Exception:
            await websocket.close(code=4401, reason="token 无效")
            return

        from uuid import UUID

        from app.db.models import User

        user = db.get(User, UUID(str(payload["sub"])))
        task = db.execute(select(Task).where(Task.id == UUID(task_id))).scalar_one_or_none()
        if task is None or user is None:
            await websocket.close(code=4404, reason="任务不存在")
            return
        if user.role == "surveyor" and task.owner_id != user.id:
            await websocket.close(code=4404, reason="任务不存在")
            return

        import asyncio

        last = None
        while True:
            progress = inference_service.get_progress(db, task)
            current = progress.model_dump(mode="json")
            if current != last:
                await websocket.send_json(current)
                last = current
            if progress.status in ("succeeded", "failed", "cancelled"):
                break
            await asyncio.sleep(1)
        await websocket.close()
    except WebSocketDisconnect:
        pass
    finally:
        db.close()
