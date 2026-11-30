"""LAI-LCS 业务后端入口。

已实现:健康检查 + 路由骨架挂载(各路由文件内为 TODO,负责人见文件头注释)。
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import CORS_ORIGINS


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


# --- 路由骨架:实现一个挂一个,取消对应注释 ---
# from app.routers import auth, tasks, polygons, stats, exports
# app.include_router(auth.router,     prefix="/api/v1")
# app.include_router(tasks.router,    prefix="/api/v1")
# app.include_router(polygons.router, prefix="/api/v1")
# app.include_router(stats.router,    prefix="/api/v1")
# app.include_router(exports.router,  prefix="/api/v1")
