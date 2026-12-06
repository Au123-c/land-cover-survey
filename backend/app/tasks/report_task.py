"""PDF 报告异步任务（Celery）。"""
import logging
from uuid import UUID

from app.db.database import sync_session
from app.db.models import Task
from app.services import report_service
from app.tasks.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(bind=True, max_retries=1)
def generate_report(self, task_id: str, version: int, report_id: str, snapshot: str | None):
    with sync_session() as db:
        try:
            task = db.get(Task, UUID(task_id))
            if task is None:
                report_service.mark_failed(task_id, report_id, "任务不存在")
                return
            report_service.build_pdf(db, task, int(version), report_id, snapshot)
            report_service.mark_ready(task_id, report_id)
        except Exception as exc:  # noqa: BLE001
            logger.exception("报告生成失败 report_id=%s", report_id)
            report_service.mark_failed(task_id, report_id, str(exc))
            raise self.retry(exc=exc, countdown=3)
