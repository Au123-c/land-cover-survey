"""LAI-LCS 业务后端入口。

路由骨架已全部挂载——`uvicorn app.main:app` 启动后 http://localhost:8000/docs
能看到全部 22 个接口(未实现的返回 501 TODO)。各负责人只填自己文件的函数体。
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import CORS_ORIGINS
from app.routers import auth, exports, polygons, stats, tasks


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


API = "/api/v1"
app.include_router(auth.router, prefix=API)
app.include_router(tasks.router, prefix=API)
app.include_router(polygons.router, prefix=API)
app.include_router(stats.router, prefix=API)
app.include_router(exports.router, prefix=API)
