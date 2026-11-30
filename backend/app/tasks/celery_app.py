"""【负责人 A】Celery 实例
- broker/backend = REDIS_URL
- 任务幂等: 重试时先查 inferences.status,已 succeeded 则跳过
- autoretry_for=(Exception,), retry_backoff=True, max_retries=3
"""
