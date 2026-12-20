from celery import shared_task

from apps.search.services import dispatch_due_scheduled_searches, execute_search_job
from integrations.base import TransientProviderError


@shared_task(
    bind=True,
    autoretry_for=(TransientProviderError,),
    retry_backoff=True,
    retry_jitter=True,
    max_retries=3,
)
def execute_search_job_task(self, job_id: str) -> str:
    """Execute a SearchJob asynchronously on the search queue."""
    job = execute_search_job(job_id=job_id)
    return str(job.status)


@shared_task
def dispatch_scheduled_searches_task() -> int:
    """Periodic task invoked by Celery Beat to schedule due hotel searches."""
    return dispatch_due_scheduled_searches()
