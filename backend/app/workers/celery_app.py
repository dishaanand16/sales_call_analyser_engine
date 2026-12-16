from celery import Celery

from app.core.config import get_settings

redis_url = get_settings().redis_url
celery_app = Celery("sales_intel", broker=redis_url, backend=redis_url)
celery_app.conf.update(
    # One long audio job at a time: models must not compete for memory.
    worker_concurrency=1,
    worker_prefetch_multiplier=1,
    task_acks_late=True,
    broker_connection_retry_on_startup=True,
)


@celery_app.task(name="system.ping")  # type: ignore[untyped-decorator]
def ping() -> str:
    return "pong"
