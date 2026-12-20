from django.db import models

from apps.core.models import BaseModel
from apps.sources.models import Source


class AvailabilityStatus(models.TextChoices):
    ACTIVE = "ACTIVE", "Active"
    UNAVAILABLE = "UNAVAILABLE", "Unavailable"
    BLOCKED_ROBOTS = "BLOCKED_ROBOTS", "Blocked by robots.txt"
    FAILED = "FAILED", "Collection Failed"


class CollectionStatus(models.TextChoices):
    SUCCEEDED = "SUCCEEDED", "Succeeded"
    UNCHANGED = "UNCHANGED", "Unchanged"
    UNAVAILABLE = "UNAVAILABLE", "Unavailable (404/410)"
    SKIPPED_ROBOTS = "SKIPPED_ROBOTS", "Skipped (robots.txt)"
    RATE_LIMITED = "RATE_LIMITED", "Rate Limited (429)"
    FAILED = "FAILED", "Failed"


class Advertisement(BaseModel):
    """
    Reusable global public travel advertisement record.
    Shared across hotels; hotel-specific relevance is evaluated separately in LeadMatch.
    """

    source = models.ForeignKey(
        Source,
        on_delete=models.PROTECT,
        related_name="advertisements",
    )
    canonical_url = models.URLField(max_length=1000)
    url_hash = models.CharField(max_length=64, unique=True)
    source_domain = models.CharField(max_length=255, db_index=True)
    latest_content_hash = models.CharField(max_length=64, blank=True, db_index=True)
    availability_status = models.CharField(
        max_length=24,
        choices=AvailabilityStatus.choices,
        default=AvailabilityStatus.ACTIVE,
        db_index=True,
    )
    published_at = models.DateTimeField(null=True, blank=True)
    first_seen_at = models.DateTimeField(auto_now_add=True)
    last_collected_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "advertisements_advertisement"
        ordering = ["-last_collected_at", "-created_at"]
        indexes = [
            models.Index(fields=["availability_status", "source_domain"]),
        ]

    def __str__(self) -> str:
        return self.canonical_url


class AdvertisementVersion(BaseModel):
    """Immutable snapshot of a collected advertisement at a specific content hash."""

    advertisement = models.ForeignKey(
        Advertisement,
        on_delete=models.CASCADE,
        related_name="versions",
    )
    version_number = models.PositiveIntegerField()
    title = models.CharField(max_length=500, blank=True)
    raw_content = models.TextField()
    raw_html = models.TextField(blank=True)
    content_hash = models.CharField(max_length=64, db_index=True)
    metadata = models.JSONField(default=dict)
    captured_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "advertisements_version"
        ordering = ["-version_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["advertisement", "version_number"],
                name="uq_ad_version_ad_number",
            ),
        ]
        indexes = [
            models.Index(fields=["advertisement", "-version_number"]),
        ]

    def __str__(self) -> str:
        return f"{self.advertisement_id} v{self.version_number}"


class CollectionRun(BaseModel):
    """Audit log of every HTTP/API collection attempt for an advertisement URL."""

    source = models.ForeignKey(
        Source,
        on_delete=models.PROTECT,
        related_name="collection_runs",
    )
    advertisement = models.ForeignKey(
        Advertisement,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="collection_runs",
    )
    target_url = models.URLField(max_length=1000)
    url_hash = models.CharField(max_length=64, db_index=True)
    http_status = models.PositiveIntegerField(null=True, blank=True)
    status = models.CharField(
        max_length=24,
        choices=CollectionStatus.choices,
        db_index=True,
    )
    retry_count = models.PositiveIntegerField(default=0)
    error_message = models.TextField(blank=True)
    collected_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "advertisements_collection_run"
        ordering = ["-collected_at"]
        indexes = [
            models.Index(fields=["url_hash", "status"]),
        ]

    def __str__(self) -> str:
        return f"CollectionRun({self.target_url} [{self.status}])"
