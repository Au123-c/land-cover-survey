"""Celery 平台配置。"""
import os

from celery import Celery

REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379/0")

celery_app = Celery(
    "lailcs",
    broker=REDIS_URL,
    backend=REDIS_URL,
    include=["app.tasks.inference_task", "app.tasks.report_task"],
)

celery_app.conf.update(
    task_acks_late=True,                 # worker 崩溃任务不丢
    worker_prefetch_multiplier=1,        # 长任务公平调度
    task_track_started=True,
    result_expires=3600,
)
