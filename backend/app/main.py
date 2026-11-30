"""LAI-LCS 业务后端入口。

路由骨架已全部挂载——`uvicorn app.main:app` 启动后 http://localhost:8000/docs
能看到全部 24 个接口(未实现的返回 501 TODO)。各负责人只填自己文件的函数体。
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from app.config import CORS_ORIGINS
from app.routers import auth, exports, images, internal, polygons, stats, tasks


@asynccontextmanager
async def lifespan(app: FastAPI):
    # TODO(D): 启动时检查 DB 连接 + postgis 扩展; Alembic 由 start.sh 执行
    yield


app = FastAPI(title="LAI-LCS API", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS.split(","),
    allow_methods=["*"],
    allow_headers=["*"],
    allow_credentials=True,
)


@app.get("/api/v1/health")
async def health():
    return {"status": "ok", "service": "lailcs-backend"}


@app.websocket("/ws/tasks/{task_id}/progress")
async def ws_progress(websocket: WebSocket, task_id: str):
    """推理进度推送(契约 docs/00-api-contract.md §4)。

    TODO(A): 从 inferences 表/Redis channel 读取进度,每秒推送;
    payload 与 GET /tasks/{id}/progress 完全同构,断线由前端轮询兜底。
    """
    await websocket.accept()
    try:
        while True:
            await websocket.receive_text()   # 占位:实为服务端单推,收到心跳才发
            await websocket.send_json({
                "status": "pending", "progress": 0.0,
                "patches_done": 0, "patches_total": 0,
            })
    except WebSocketDisconnect:
        pass


API = "/api/v1"
app.include_router(auth.router, prefix=API)
app.include_router(tasks.router, prefix=API)
app.include_router(images.router, prefix=API)
app.include_router(polygons.router, prefix=API)
app.include_router(stats.router, prefix=API)
app.include_router(exports.router, prefix=API)
app.include_router(internal.router, prefix="/internal")   # 容器网络内,不走 /api/v1,见 00-handoff-formats.md §1
