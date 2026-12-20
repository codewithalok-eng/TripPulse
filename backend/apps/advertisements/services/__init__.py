import hashlib
from datetime import datetime
from typing import Any
from urllib.parse import urlparse

from django.db import transaction
from django.utils import timezone

from apps.advertisements.models import (
    Advertisement,
    AdvertisementVersion,
    AvailabilityStatus,
    CollectionRun,
    CollectionStatus,
)
from apps.advertisements.services.fetcher import (
    BasePageFetcher,
    FetchedDocument,
    ParsedAdvertisementContent,
    get_page_fetcher,
    parse_advertisement_html,
)
from apps.search.models import SearchResult
from apps.search.services import canonicalize_url, hash_url
from apps.sources.models import Source, SourceType
from integrations.base import TransientProviderError


def compute_content_hash(*, title: str, clean_text: str) -> str:
    normalized = f"{title.strip()}\n{clean_text.strip()}".encode()
    return hashlib.sha256(normalized).hexdigest()


def collect_url(
    *,
    target_url: str,
    source: Source,
    fallback_title: str = "",
    fallback_snippet: str = "",
    fetcher: BasePageFetcher | None = None,
    retry_count: int = 0,
    dispatch_extraction: bool = True,
    prefetched_body: str = "",
    prefetched_title: str = "",
    prefetched_published_at: datetime | None = None,
    prefetched_metadata: dict[str, Any] | None = None,
) -> tuple[Advertisement | None, CollectionRun]:
    """
    Collect permitted public advertisement content from a URL (or API-fetched social post).
    Deduplicates by canonical url_hash and creates a new AdvertisementVersion
    only when content_hash changes.
    """
    canon_url = canonicalize_url(target_url)
    u_hash = hash_url(canon_url)
    domain = urlparse(canon_url).netloc.lower()
    active_fetcher = fetcher or get_page_fetcher()

    if prefetched_body.strip():
        doc = FetchedDocument(
            url=canon_url,
            http_status=200,
            content_type="text/plain; charset=utf-8",
            body=prefetched_body,
            robots_allowed=True,
        )
    else:
        try:
            doc = active_fetcher.fetch(
                canon_url,
                respects_robots_txt=source.respects_robots_txt,
            )
        except TransientProviderError as exc:
            ad = Advertisement.objects.filter(url_hash=u_hash).first()
            is_rate_limit = "429" in str(exc)
            CollectionRun.objects.create(
                source=source,
                advertisement=ad,
                target_url=canon_url,
                url_hash=u_hash,
                http_status=429 if is_rate_limit else None,
                status=CollectionStatus.RATE_LIMITED if is_rate_limit else CollectionStatus.FAILED,
                retry_count=retry_count,
                error_message=str(exc),
            )
            raise

    with transaction.atomic():
        if not doc.robots_allowed:
            ad, _ = Advertisement.objects.get_or_create(
                url_hash=u_hash,
                defaults={
                    "source": source,
                    "canonical_url": canon_url,
                    "source_domain": domain,
                    "availability_status": AvailabilityStatus.BLOCKED_ROBOTS,
                },
            )
            if ad.availability_status != AvailabilityStatus.BLOCKED_ROBOTS:
                ad.availability_status = AvailabilityStatus.BLOCKED_ROBOTS
                ad.save(update_fields=["availability_status", "updated_at"])

            run = CollectionRun.objects.create(
                source=source,
                advertisement=ad,
                target_url=canon_url,
                url_hash=u_hash,
                http_status=None,
                status=CollectionStatus.SKIPPED_ROBOTS,
                retry_count=retry_count,
                error_message="Disallowed by robots.txt",
            )
            return ad, run

        if doc.http_status in {404, 410}:
            ad = Advertisement.objects.filter(url_hash=u_hash).first()
            if ad is not None:
                ad.availability_status = AvailabilityStatus.UNAVAILABLE
                ad.last_collected_at = timezone.now()
                ad.save(update_fields=["availability_status", "last_collected_at", "updated_at"])
            run = CollectionRun.objects.create(
                source=source,
                advertisement=ad,
                target_url=canon_url,
                url_hash=u_hash,
                http_status=doc.http_status,
                status=CollectionStatus.UNAVAILABLE,
                retry_count=retry_count,
                error_message=f"Page unavailable (HTTP {doc.http_status}).",
            )
            return ad, run

        if doc.http_status != 200:
            ad = Advertisement.objects.filter(url_hash=u_hash).first()
            if ad is not None:
                ad.availability_status = AvailabilityStatus.FAILED
                ad.save(update_fields=["availability_status", "updated_at"])
            run = CollectionRun.objects.create(
                source=source,
                advertisement=ad,
                target_url=canon_url,
                url_hash=u_hash,
                http_status=doc.http_status,
                status=CollectionStatus.FAILED,
                retry_count=retry_count,
                error_message=f"Unexpected HTTP status {doc.http_status}; never bypassed.",
            )
            return ad, run

        if prefetched_body.strip():
            parsed = ParsedAdvertisementContent(
                title=(prefetched_title or fallback_title).strip()[:500],
                clean_text=prefetched_body.strip(),
                raw_html="",
                published_at=prefetched_published_at,
                metadata={
                    "char_count": len(prefetched_body.strip()),
                    **(prefetched_metadata or {}),
                },
            )
        else:
            parsed = parse_advertisement_html(
                raw_body=doc.body,
                fallback_title=fallback_title,
                fallback_snippet=fallback_snippet,
            )
        c_hash = compute_content_hash(title=parsed.title, clean_text=parsed.clean_text)
        now = timezone.now()

        ad, created = Advertisement.objects.get_or_create(
            url_hash=u_hash,
            defaults={
                "source": source,
                "canonical_url": canon_url,
                "source_domain": domain,
                "latest_content_hash": c_hash,
                "availability_status": AvailabilityStatus.ACTIVE,
                "published_at": parsed.published_at,
                "last_collected_at": now,
            },
        )

        if created or ad.latest_content_hash != c_hash:
            latest_ver = ad.versions.order_by("-version_number").first()
            next_version = (latest_ver.version_number + 1) if latest_ver else 1
            new_ver = AdvertisementVersion.objects.create(
                advertisement=ad,
                version_number=next_version,
                title=parsed.title,
                raw_content=parsed.clean_text,
                raw_html=parsed.raw_html,
                content_hash=c_hash,
                metadata=parsed.metadata,
            )
            if dispatch_extraction:
                from apps.travel_intelligence.tasks import extract_advertisement_version_task

                ver_id_str = str(new_ver.id)
                transaction.on_commit(lambda: extract_advertisement_version_task.delay(ver_id_str))
            ad.latest_content_hash = c_hash
            ad.availability_status = AvailabilityStatus.ACTIVE
            if parsed.published_at is not None:
                ad.published_at = parsed.published_at
            ad.last_collected_at = now
            ad.save(
                update_fields=[
                    "latest_content_hash",
                    "availability_status",
                    "published_at",
                    "last_collected_at",
                    "updated_at",
                ]
            )
            run_status = CollectionStatus.SUCCEEDED
        else:
            ad.availability_status = AvailabilityStatus.ACTIVE
            ad.last_collected_at = now
            ad.save(update_fields=["availability_status", "last_collected_at", "updated_at"])
            run_status = CollectionStatus.UNCHANGED

        run = CollectionRun.objects.create(
            source=source,
            advertisement=ad,
            target_url=canon_url,
            url_hash=u_hash,
            http_status=doc.http_status,
            status=run_status,
            retry_count=retry_count,
        )
        return ad, run


@transaction.atomic
def collect_for_search_result(
    *,
    search_result_id: str,
    fetcher: BasePageFetcher | None = None,
    retry_count: int = 0,
) -> Advertisement | None:
    """Collect an advertisement for a discovered SearchResult and link them."""
    sr = SearchResult.objects.select_related("source", "advertisement").filter(
        id=search_result_id
    ).first()
    if sr is None:
        return None

    # Social APIs (e.g., YouTube videos.list) already include the untruncated post/video text,
    # avoiding fragile scraping of JS-rendered pages while still preserving canonical URLs.
    prefetched_body = ""
    prefetched_meta: dict[str, Any] | None = None
    if sr.source.source_type == SourceType.SOCIAL_API and isinstance(sr.raw_metadata, dict):
        full_post = sr.raw_metadata.get("full_post_text")
        if isinstance(full_post, str) and full_post.strip():
            prefetched_body = full_post
            prefetched_meta = {
                "platform": sr.raw_metadata.get("platform", ""),
                "author_name": sr.raw_metadata.get("author_name", ""),
                "social_profile_url": sr.raw_metadata.get("social_profile_url", ""),
            }

    ad, run = collect_url(
        target_url=sr.canonical_url,
        source=sr.source,
        fallback_title=sr.title_snippet,
        fallback_snippet=sr.description_snippet,
        fetcher=fetcher,
        retry_count=retry_count,
        prefetched_body=prefetched_body,
        prefetched_title=sr.title_snippet,
        prefetched_published_at=sr.published_at,
        prefetched_metadata=prefetched_meta,
    )
    if ad is not None and sr.advertisement_id != ad.id:
        sr.advertisement = ad
        sr.save(update_fields=["advertisement", "updated_at"])

    # If the ad already had an extraction run (UNCHANGED), ensure leads are scored for this hotel too
    if ad is not None and run.status == CollectionStatus.UNCHANGED:
        from apps.leads.tasks import generate_leads_for_extraction_run_task
        from apps.travel_intelligence.models import ExtractionRun, ExtractionStatus

        latest_run = (
            ExtractionRun.objects.filter(
                advertisement_version__advertisement=ad,
                status__in=[ExtractionStatus.SUCCEEDED, ExtractionStatus.PARTIAL_VERIFICATION],
            )
            .order_by("-executed_at")
            .first()
        )
        if latest_run is not None:
            latest_run_id = str(latest_run.id)
            transaction.on_commit(
                lambda: generate_leads_for_extraction_run_task.delay(latest_run_id)
            )
    return ad
