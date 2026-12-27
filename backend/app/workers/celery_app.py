from celery import Celery

from app.core.config import get_settings

redis_url = get_settings().redis_url
celery_app = Celery(
    "sales_intel", broker=redis_url, backend=redis_url, include=["app.workers.tasks"]
)
celery_app.conf.update(
    # One long audio job at a time: models must not compete for memory.
    worker_concurrency=1,
    worker_prefetch_multiplier=1,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    broker_connection_retry_on_startup=True,
    result_expires=24 * 3600,
)


@celery_app.task(name="system.ping")  # type: ignore[untyped-decorator]
def ping() -> str:
    return "pong"
