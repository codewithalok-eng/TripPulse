from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.core.models import TenantScopedModel
from apps.hotels.models import HotelProfile, HotelSearchConfiguration
from apps.sources.models import Source


class SearchTriggerType(models.TextChoices):
    MANUAL = "MANUAL", "Manual"
    SCHEDULED = "SCHEDULED", "Scheduled"


class SearchJobStatus(models.TextChoices):
    PENDING = "PENDING", "Pending"
    RUNNING = "RUNNING", "Running"
    COMPLETED = "COMPLETED", "Completed"
    PARTIAL = "PARTIAL", "Partial"
    FAILED = "FAILED", "Failed"
    CANCELLED = "CANCELLED", "Cancelled"


class SearchQueryStatus(models.TextChoices):
    PENDING = "PENDING", "Pending"
    COMPLETED = "COMPLETED", "Completed"
    FAILED = "FAILED", "Failed"
    SKIPPED = "SKIPPED", "Skipped"


class SearchJob(TenantScopedModel):
    """Represents one search execution run for a specific hotel."""

    hotel = models.ForeignKey(
        HotelProfile,
        on_delete=models.CASCADE,
        related_name="search_jobs",
    )
    config = models.ForeignKey(
        HotelSearchConfiguration,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="search_jobs",
    )
    triggered_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="triggered_search_jobs",
    )
    trigger_type = models.CharField(
        max_length=20,
        choices=SearchTriggerType.choices,
        default=SearchTriggerType.MANUAL,
        db_index=True,
    )
    status = models.CharField(
        max_length=20,
        choices=SearchJobStatus.choices,
        default=SearchJobStatus.PENDING,
        db_index=True,
    )
    idempotency_key = models.CharField(max_length=128, blank=True, db_index=True)
    total_queries = models.PositiveIntegerField(default=0)
    executed_queries = models.PositiveIntegerField(default=0)
    total_results = models.PositiveIntegerField(default=0)
    error_message = models.TextField(blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "search_job"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "idempotency_key"],
                condition=~Q(idempotency_key=""),
                name="uq_search_job_org_idempotency",
            ),
        ]
        indexes = [
            models.Index(fields=["organization", "hotel", "status"]),
        ]

    def __str__(self) -> str:
        return f"SearchJob({self.hotel.name} [{self.status}])"


class SearchQuery(TenantScopedModel):
    """Generated query executed against an authorized source within a SearchJob."""

    search_job = models.ForeignKey(
        SearchJob,
        on_delete=models.CASCADE,
        related_name="queries",
    )
    source = models.ForeignKey(
        Source,
        on_delete=models.PROTECT,
        related_name="search_queries",
    )
    query_text = models.CharField(max_length=500)
    query_strategy = models.CharField(max_length=64, default="CUSTOM")
    status = models.CharField(
        max_length=20,
        choices=SearchQueryStatus.choices,
        default=SearchQueryStatus.PENDING,
        db_index=True,
    )
    result_count = models.PositiveIntegerField(default=0)
    error_message = models.TextField(blank=True)
    executed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "search_query"
        ordering = ["created_at"]
        indexes = [
            models.Index(fields=["search_job", "status"]),
        ]

    def __str__(self) -> str:
        return f"{self.query_text} ({self.status})"


class SearchResult(TenantScopedModel):
    """Discovered candidate URL returned by a SearchQuery."""

    search_job = models.ForeignKey(
        SearchJob,
        on_delete=models.CASCADE,
        related_name="results",
    )
    search_query = models.ForeignKey(
        SearchQuery,
        on_delete=models.CASCADE,
        related_name="results",
    )
    source = models.ForeignKey(
        Source,
        on_delete=models.PROTECT,
        related_name="search_results",
    )
    advertisement = models.ForeignKey(
        "advertisements.Advertisement",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="search_results",
    )
    result_url = models.URLField(max_length=1000)
    canonical_url = models.URLField(max_length=1000)
    url_hash = models.CharField(max_length=64, db_index=True)
    rank_position = models.PositiveIntegerField(default=1)
    title_snippet = models.CharField(max_length=500, blank=True)
    description_snippet = models.TextField(blank=True)
    source_domain = models.CharField(max_length=255, blank=True)
    published_at = models.DateTimeField(null=True, blank=True)
    raw_metadata = models.JSONField(default=dict)

    class Meta:
        db_table = "search_result"
        ordering = ["rank_position", "created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["search_job", "url_hash"],
                name="uq_search_result_job_url_hash",
            ),
        ]
        indexes = [
            models.Index(fields=["organization", "url_hash"]),
        ]

    def __str__(self) -> str:
        return self.title_snippet or self.canonical_url
