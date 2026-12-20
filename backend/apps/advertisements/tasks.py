from celery import shared_task

from apps.advertisements.models import Advertisement
from apps.advertisements.services import collect_for_search_result, collect_url
from integrations.base import TransientProviderError


@shared_task(
    bind=True,
    autoretry_for=(TransientProviderError,),
    retry_backoff=True,
    retry_jitter=True,
    max_retries=3,
)
def collect_search_result_task(self, search_result_id: str) -> str | None:
    """Collect public advertisement content for a SearchResult."""
    ad = collect_for_search_result(
        search_result_id=search_result_id,
        retry_count=self.request.retries,
    )
    return str(ad.id) if ad else None


@shared_task(
    bind=True,
    autoretry_for=(TransientProviderError,),
    retry_backoff=True,
    retry_jitter=True,
    max_retries=3,
)
def collect_advertisement_url_task(self, advertisement_id: str) -> str:
    """Re-collect content for an existing Advertisement."""
    ad = Advertisement.objects.select_related("source").get(id=advertisement_id)
    _, run = collect_url(
        target_url=ad.canonical_url,
        source=ad.source,
        retry_count=self.request.retries,
    )
    return str(run.status)
