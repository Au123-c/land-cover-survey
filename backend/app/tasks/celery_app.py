"""【负责人 A】Celery 实例——本文件是完整实现,不用填,直接用。"""
import os

from celery import Celery

REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379/0")

celery_app = Celery(
    "lailcs",
    broker=REDIS_URL,
    backend=REDIS_URL,
    include=["app.tasks.inference_task"],
)

celery_app.conf.update(
    task_acks_late=True,                 # worker 崩溃任务不丢
    worker_prefetch_multiplier=1,        # 长任务公平调度
    task_track_started=True,
    result_expires=3600,
)

# 任务注册表:app/tasks/inference_task.py 中 @celery_app.task 装饰即自动挂上
