"""全局配置。

容器里由 docker compose 的 `env_file: backend/.env` 注入；本地跑 pytest 时
可以用 backend/.env 或直接设环境变量。所有路径都在共享卷 /data 下面，
backend / worker / inference 三个容器挂的是同一个卷。
"""
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent          # backend/
load_dotenv(BASE_DIR / ".env")                             # 不存在就静默跳过


def _bool(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


class Settings:
    def __init__(self) -> None:
        # --- 基础 ---
        self.DATABASE_URL: str = os.getenv(
            "DATABASE_URL", "postgresql+psycopg2://lailcs:lailcs@db:5432/lailcs"
        )
        self.REDIS_URL: str = os.getenv("REDIS_URL", "redis://redis:6379/0")
        self.APP_NAME: str = "LAI-LCS 低空航拍城乡地表覆盖智能调查与编辑系统"
        self.API_PREFIX: str = "/api/v1"

        # --- 认证 ---
        # 兼容旧 .env 的 SECRET_KEY 写法
        self.JWT_SECRET: str = os.getenv("JWT_SECRET") or os.getenv("SECRET_KEY") or "dev-secret-change-me"
        self.JWT_ALGORITHM: str = "HS256"
        self.ACCESS_TOKEN_HOURS: int = int(os.getenv("ACCESS_TOKEN_HOURS", "24"))
        self.REFRESH_TOKEN_DAYS: int = int(os.getenv("REFRESH_TOKEN_DAYS", "7"))

        # --- 数据目录（共享卷）---
        self.DATA_DIR: Path = Path(os.getenv("DATA_DIR", "/data"))
        self.UPLOAD_DIR: Path = self.DATA_DIR / "uploads"
        self.PREVIEW_DIR: Path = self.DATA_DIR / "previews"
        self.RESULT_DIR: Path = self.DATA_DIR / "results"
        self.REPORT_DIR: Path = self.DATA_DIR / "reports"

        # --- 上传限制 ---
        self.MAX_UPLOAD_MB: int = int(os.getenv("MAX_UPLOAD_MB", "200"))
        self.MAX_IMAGES_PER_TASK: int = int(os.getenv("MAX_IMAGES_PER_TASK", "50"))
        self.UPLOAD_CHUNK = 1024 * 1024                       # 1MB 分块写盘

        # --- 推理 ---
        self.INFERENCE_URL: str = os.getenv("INFERENCE_URL", "http://inference:8001")
        self.BACKEND_INTERNAL_URL: str = os.getenv("BACKEND_INTERNAL_URL", "http://backend:8000")
        self.INTERNAL_TOKEN: str = os.getenv("INTERNAL_TOKEN", "dev-internal-token")
        self.MODEL_VARIANT: str = os.getenv("MODEL_VARIANT", "mock")
        self.NUM_OUTPUT_CLASSES: int = int(os.getenv("NUM_OUTPUT_CLASSES", "7"))
        self.DEFAULT_MODEL: str = os.getenv("DEFAULT_MODEL", "loveda_convnext_base")
        self.INFER_TIMEOUT_SECONDS: int = int(os.getenv("INFER_TIMEOUT_SECONDS", "1800"))

        # --- 多边形重叠裁剪（契约 §4.5 P1）---
        self.CLIP_ENABLED: bool = _bool("CLIP_ENABLED", False)

        # --- CORS ---
        origins = os.getenv("CORS_ORIGINS", "http://localhost:3000,http://localhost:5173")
        self.CORS_ORIGINS: list[str] = [o.strip() for o in origins.split(",") if o.strip()]

    def ensure_dirs(self) -> None:
        for d in (self.UPLOAD_DIR, self.PREVIEW_DIR, self.RESULT_DIR, self.REPORT_DIR):
            d.mkdir(parents=True, exist_ok=True)


settings = Settings()
