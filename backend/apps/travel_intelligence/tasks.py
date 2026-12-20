from celery import shared_task

from apps.travel_intelligence.services import CURRENT_PROMPT_VERSION, extract_advertisement_version
from integrations.base import TransientProviderError


@shared_task(
    bind=True,
    autoretry_for=(TransientProviderError,),
    retry_backoff=True,
    retry_jitter=True,
    max_retries=3,
)
def extract_advertisement_version_task(
    self,
    advertisement_version_id: str,
    prompt_version: str = CURRENT_PROMPT_VERSION,
    force_rerun: bool = False,
) -> str:
    """Run AI structured extraction asynchronously on the extraction queue."""
    run = extract_advertisement_version(
        advertisement_version_id=advertisement_version_id,
        prompt_version=prompt_version,
        force_rerun=force_rerun,
    )
    return str(run.status)
