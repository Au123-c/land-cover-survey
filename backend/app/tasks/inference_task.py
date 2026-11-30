"""【负责人 A】异步推理主任务——签名已定,只填 TODO。
流程: inferences 置 running -> 调推理服务 -> 收 features -> sp_commit_version 写库
      -> inferences 置 succeeded / tasks 置 reviewing -> 进度全程写库(不只 WS!)
幂等: 重试时若 inferences.status 已是 succeeded 直接返回,不重复写多边形。
"""
import json

import httpx
from sqlalchemy import text

from app.config import INFERENCE_URL
from app.db.database import sync_session  # TODO(A): celery 是同步 worker,需提供同步 session
from app.tasks.celery_app import celery_app


@celery_app.task(
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=True,
    max_retries=3,
)
def run_inference(self, inference_id: str, task_id: str, image_path: str) -> str:
    """TODO(A) 步骤:
    1) 幂等检查: inferences.status == 'succeeded' -> 直接 return(重试保护)
    2) httpx.post(f"{INFERENCE_URL}/infer", json={...}, timeout=30) -> patches_total
    3) 订阅 Redis 'infer:{inference_id}' 或轮询,把进度 UPDATE 到 inferences.progress
    4) 推理完成后拿到 features(json) -> CALL sp_commit_version(task_id,'infer',
       'AI 推理 v{n}', NULL, features_json) —— 走存储过程,与人工编辑同路径
    5) inferences.status='succeeded', finished_at=now; tasks.status='reviewing'
    失败路径: except -> error_message 落库, tasks.status='failed', raise(触发重试)
    """
    raise NotImplementedError("TODO by A")
