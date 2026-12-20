import hashlib
from datetime import datetime
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse
from uuid import UUID

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.accounts.models import User
from apps.hotels.models import HotelSearchConfiguration
from apps.hotels.selectors import get_hotel_for_organization
from apps.organizations.models import Organization, OrganizationStatus
from apps.search.models import (
    SearchJob,
    SearchJobStatus,
    SearchQuery,
    SearchQueryStatus,
    SearchResult,
    SearchTriggerType,
)
from apps.search.selectors import get_search_job_for_organization
from apps.search.services.query_generator import generate_queries_for_hotel
from apps.sources.models import Source, SourceType
from apps.subscriptions.services import check_and_consume_search_quota
from common.exceptions import ApplicationError, QuotaExceededError
from integrations.base import PermanentProviderError, TransientProviderError
from integrations.search_providers import BaseSearchProvider, RawSearchHit, get_search_provider
from integrations.social_providers import BaseSocialProvider, get_social_provider

TRACKING_QUERY_PARAMS = frozenset({"fbclid", "gclid", "mc_cid", "mc_eid", "ref", "ref_src"})


def canonicalize_url(raw_url: str) -> str:
    """Normalize a URL by stripping fragments and tracking parameters."""
    parsed = urlparse(raw_url.strip())
    scheme = (parsed.scheme or "https").lower()
    netloc = parsed.netloc.lower()
    path = parsed.path.rstrip("/") or "/"
    # Strip tracking query parameters so identical URLs from different campaigns deduplicate cleanly.
    filtered_params = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=False)
        if not k.lower().startswith("utm_") and k.lower() not in TRACKING_QUERY_PARAMS
    ]
    filtered_params.sort()
    query = urlencode(filtered_params)
    return urlunparse((scheme, netloc, path, "", query, ""))


def hash_url(canonical_url: str) -> str:
    return hashlib.sha256(canonical_url.encode("utf-8")).hexdigest()


def _cron_field_matches(field: str, value: int) -> bool:
    for part in field.split(","):
        part = part.strip()
        if part == "*":
            return True
        if "/" in part:
            base, step_str = part.split("/", 1)
            step = int(step_str)
            if step <= 0:
                continue
            if base == "*":
                if value % step == 0:
                    return True
            elif "-" in base:
                start, end = map(int, base.split("-", 1))
                if start <= value <= end and (value - start) % step == 0:
                    return True
        elif "-" in part:
            start, end = map(int, part.split("-", 1))
            if start <= value <= end:
                return True
        elif int(part) == value:
            return True
    return False


def cron_matches_datetime(cron_expr: str, dt: datetime) -> bool:
    """Evaluate a standard 5-field cron expression against a timezone-aware datetime."""
    parts = cron_expr.strip().split()
    if len(parts) != 5:
        return False
    minute_f, hour_f, dom_f, month_f, dow_f = parts
    # Cron day-of-week: 0=Sunday..6=Saturday (Python weekday: 0=Monday..6=Sunday)
    cron_dow = (dt.weekday() + 1) % 7
    try:
        return (
            _cron_field_matches(minute_f, dt.minute)
            and _cron_field_matches(hour_f, dt.hour)
            and _cron_field_matches(dom_f, dt.day)
            and _cron_field_matches(month_f, dt.month)
            and _cron_field_matches(dow_f, cron_dow)
        )
    except ValueError:
        return False


def _resolve_active_sources(
    *,
    requested_codes: list[str] | None = None,
    config: HotelSearchConfiguration | None = None,
) -> list[Source]:
    codes = requested_codes or (config.preferred_sources if config else [])
    if codes:
        sources = list(Source.objects.filter(code__in=codes, is_active=True))
        if not sources:
            raise ValidationError({"source_codes": ["No active authorized sources matched."]})
        return sources

    configured_key = getattr(settings, "SEARCH_PROVIDER", "mock").lower()
    matching = list(
        Source.objects.filter(
            is_active=True,
            source_type=SourceType.SEARCH_API,
            provider_key=configured_key,
        )
    )
    if matching:
        return matching

    fallback = list(Source.objects.filter(is_active=True, source_type=SourceType.SEARCH_API)[:1])
    if not fallback:
        raise ApplicationError(
            "No active search sources are configured in the platform.",
            code="NO_ACTIVE_SOURCES",
        )
    return fallback


@transaction.atomic
def create_and_dispatch_search_job(
    *,
    organization: Organization,
    hotel_id: UUID,
    triggered_by: User | None = None,
    trigger_type: str = SearchTriggerType.MANUAL,
    source_codes: list[str] | None = None,
    max_queries: int = 10,
    idempotency_key: str = "",
    dispatch_async: bool = True,
) -> SearchJob:
    """Create a SearchJob, enforce quota, generate dynamic queries, and queue execution."""
    clean_idem = idempotency_key.strip()
    if clean_idem:
        existing = SearchJob.objects.for_organization(organization.id).filter(
            idempotency_key=clean_idem
        ).first()
        if existing is not None:
            return existing

    hotel = get_hotel_for_organization(organization=organization, hotel_id=hotel_id)
    if not hotel.is_active:
        raise ValidationError({"hotel_id": ["Cannot run searches for an inactive hotel."]})

    config = getattr(hotel, "search_configuration", None)
    sources = _resolve_active_sources(requested_codes=source_codes, config=config)
    generated_queries = generate_queries_for_hotel(
        hotel=hotel,
        config=config,
        max_queries=max_queries,
    )
    if not generated_queries:
        raise ValidationError({"hotel_id": ["Unable to generate search queries for this hotel."]})

    check_and_consume_search_quota(organization=organization, units=1)

    job = SearchJob.objects.create(
        organization=organization,
        hotel=hotel,
        config=config,
        triggered_by=triggered_by,
        trigger_type=trigger_type,
        status=SearchJobStatus.PENDING,
        idempotency_key=clean_idem,
        total_queries=len(generated_queries) * len(sources),
    )

    query_objs: list[SearchQuery] = []
    for source in sources:
        for gen in generated_queries:
            query_objs.append(
                SearchQuery(
                    organization=organization,
                    search_job=job,
                    source=source,
                    query_text=gen.text,
                    query_strategy=gen.strategy,
                    status=SearchQueryStatus.PENDING,
                )
            )
    SearchQuery.objects.bulk_create(query_objs)

    if dispatch_async:
        from apps.search.tasks import execute_search_job_task

        job_id_str = str(job.id)
        # Dispatch only after DB commit so the worker never reads an uncommitted SearchJob row.
        transaction.on_commit(lambda: execute_search_job_task.delay(job_id_str))

    return job


def _fetch_hits_for_source(
    *,
    source: Source,
    query_text: str,
    provider_override: BaseSearchProvider | BaseSocialProvider | None = None,
) -> list[RawSearchHit]:
    """Execute a query against either a web Search API or an authorized Social API."""
    if source.source_type == SourceType.SOCIAL_API:
        social_provider = (
            provider_override
            if isinstance(provider_override, BaseSocialProvider)
            else get_social_provider(source.provider_key)
        )
        posts = social_provider.fetch_public_posts(query_text, max_results=10)
        return [
            RawSearchHit(
                url=post.url,
                title=post.title[:500],
                snippet=post.content[:600],
                rank_position=idx,
                source_domain=urlparse(post.url).netloc.lower(),
                published_at=post.published_at,
                raw_metadata={
                    **post.raw_metadata,
                    "platform": post.platform,
                    "author_name": post.author_name,
                    "social_profile_url": post.social_profile_url,
                    "full_post_text": post.content,
                },
            )
            for idx, post in enumerate(posts, start=1)
        ]

    search_provider = (
        provider_override
        if isinstance(provider_override, BaseSearchProvider)
        else get_search_provider(source.provider_key)
    )
    return search_provider.search(query_text, country="in", num_results=10)


def execute_search_job(
    *,
    job_id: UUID | str,
    provider_override: BaseSearchProvider | BaseSocialProvider | None = None,
    dispatch_collection: bool = True,
) -> SearchJob:
    """Execute pending SearchQueries for a SearchJob idempotently."""
    with transaction.atomic():
        job = (
            SearchJob.objects.select_for_update()
            .select_related("hotel", "organization")
            .filter(id=job_id)
            .first()
        )
        if job is None:
            raise ApplicationError("Search job not found.", code="NOT_FOUND")
        if job.status in {SearchJobStatus.CANCELLED, SearchJobStatus.COMPLETED}:
            return job
        if job.started_at is None:
            job.started_at = timezone.now()
        job.status = SearchJobStatus.RUNNING
        job.save(update_fields=["status", "started_at", "updated_at"])

    queries = list(
        SearchQuery.objects.select_related("source")
        .filter(search_job=job, status=SearchQueryStatus.PENDING)
        .order_by("created_at")
    )

    existing_hashes = set(
        SearchResult.objects.filter(search_job=job).values_list("url_hash", flat=True)
    )
    failed_count = 0

    for sq in queries:
        job.refresh_from_db(fields=["status"])
        if job.status == SearchJobStatus.CANCELLED:
            sq.status = SearchQueryStatus.SKIPPED
            sq.save(update_fields=["status", "updated_at"])
            continue

        try:
            hits = _fetch_hits_for_source(
                source=sq.source,
                query_text=sq.query_text,
                provider_override=provider_override,
            )
        except TransientProviderError:
            raise
        except PermanentProviderError as exc:
            failed_count += 1
            sq.status = SearchQueryStatus.FAILED
            sq.error_message = str(exc)
            sq.executed_at = timezone.now()
            sq.save(update_fields=["status", "error_message", "executed_at", "updated_at"])
            continue

        created_for_query = 0
        created_result_ids: list[str] = []
        for hit in hits:
            canon = canonicalize_url(str(hit.url))
            u_hash = hash_url(canon)
            if u_hash in existing_hashes:
                continue
            try:
                sr = SearchResult.objects.create(
                    organization=job.organization,
                    search_job=job,
                    search_query=sq,
                    source=sq.source,
                    result_url=str(hit.url),
                    canonical_url=canon,
                    url_hash=u_hash,
                    rank_position=hit.rank_position,
                    title_snippet=hit.title[:500],
                    description_snippet=hit.snippet,
                    source_domain=hit.source_domain[:255],
                    published_at=hit.published_at,
                    raw_metadata=hit.raw_metadata,
                )
                existing_hashes.add(u_hash)
                created_result_ids.append(str(sr.id))
                created_for_query += 1
            except IntegrityError:
                existing_hashes.add(u_hash)

        if dispatch_collection and created_result_ids:
            from apps.advertisements.tasks import collect_search_result_task

            for sr_id in created_result_ids:
                collect_search_result_task.delay(sr_id)

        sq.status = SearchQueryStatus.COMPLETED
        sq.result_count = created_for_query
        sq.executed_at = timezone.now()
        sq.save(update_fields=["status", "result_count", "executed_at", "updated_at"])

    # Finalize job counters from DB state
    all_queries = SearchQuery.objects.filter(search_job=job)
    completed_cnt = all_queries.filter(status=SearchQueryStatus.COMPLETED).count()
    failed_total = all_queries.filter(status=SearchQueryStatus.FAILED).count()
    total_results = SearchResult.objects.filter(search_job=job).count()

    job.executed_queries = completed_cnt + failed_total
    job.total_results = total_results
    job.completed_at = timezone.now()

    if job.status != SearchJobStatus.CANCELLED:
        if failed_total == 0:
            job.status = SearchJobStatus.COMPLETED
        elif completed_cnt > 0:
            job.status = SearchJobStatus.PARTIAL
        else:
            job.status = SearchJobStatus.FAILED

    job.save(
        update_fields=[
            "executed_queries",
            "total_results",
            "completed_at",
            "status",
            "updated_at",
        ]
    )
    return job


@transaction.atomic
def cancel_search_job(*, organization: Organization, job_id: UUID) -> SearchJob:
    job = get_search_job_for_organization(organization=organization, job_id=job_id)
    if job.status in {SearchJobStatus.COMPLETED, SearchJobStatus.FAILED, SearchJobStatus.CANCELLED}:
        return job
    job.status = SearchJobStatus.CANCELLED
    job.completed_at = timezone.now()
    job.save(update_fields=["status", "completed_at", "updated_at"])
    SearchQuery.objects.filter(search_job=job, status=SearchQueryStatus.PENDING).update(
        status=SearchQueryStatus.SKIPPED,
        updated_at=timezone.now(),
    )
    return job


def dispatch_due_scheduled_searches(*, now: datetime | None = None) -> int:
    """Evaluate active HotelSearchConfigurations and dispatch due scheduled searches."""
    eval_time = timezone.localtime(now or timezone.now())
    configs = (
        HotelSearchConfiguration.objects.select_related("hotel", "organization")
        .filter(
            is_auto_search_enabled=True,
            hotel__is_active=True,
            organization__status=OrganizationStatus.ACTIVE,
        )
    )
    dispatched = 0
    for cfg in configs:
        if not cron_matches_datetime(cfg.schedule_cron, eval_time):
            continue
        idem_key = f"sched:{cfg.hotel_id}:{eval_time.strftime('%Y%m%d%H%M')}"
        try:
            create_and_dispatch_search_job(
                organization=cfg.organization,
                hotel_id=cfg.hotel_id,
                triggered_by=None,
                trigger_type=SearchTriggerType.SCHEDULED,
                idempotency_key=idem_key,
            )
            dispatched += 1
        except QuotaExceededError:
            continue
    return dispatched
