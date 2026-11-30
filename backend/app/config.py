"""环境变量集中读取(12-Factor)。"""
import os

DB_HOST = os.getenv("DB_HOST", "db")
DB_PORT = os.getenv("DB_PORT", "5432")
DB_USER = os.getenv("DB_USER", "lailcs")
DB_PASSWORD = os.getenv("DB_PASSWORD", "changeme")
DB_NAME = os.getenv("DB_NAME", "lailcs")

REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379/0")
INFERENCE_URL = os.getenv("INFERENCE_URL", "http://inference:8001")

SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret")
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
CORS_ORIGINS = os.getenv("CORS_ORIGINS", "http://localhost:3000")

# 坐标系约定(答辩高频问题,勿改):
# 库内存储 EPSG:4326 (WGS84);面积计算投影 EPSG:4526 (CGCS2000 3度带)
SRS_STORAGE = 4326
SRS_AREA = 4526

UPLOAD_DIR = os.getenv("UPLOAD_DIR", "/app/uploads")
