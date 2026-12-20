from django.db import models

from apps.core.models import BaseModel


class SourceType(models.TextChoices):
    SEARCH_API = "SEARCH_API", "Search Engine API"
    SOCIAL_API = "SOCIAL_API", "Social / Video API"
    TRAVEL_DIRECTORY = "TRAVEL_DIRECTORY", "Travel Directory"
    BLOG = "BLOG", "Travel Blog"
    OTHER = "OTHER", "Other"


class Source(BaseModel):
    """Registry of authorized public travel advertisement discovery sources."""

    code = models.CharField(max_length=64, unique=True)
    name = models.CharField(max_length=150)
    source_type = models.CharField(
        max_length=32,
        choices=SourceType.choices,
        default=SourceType.SEARCH_API,
    )
    provider_key = models.CharField(max_length=64, default="mock")
    base_url = models.URLField(max_length=300, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)
    respects_robots_txt = models.BooleanField(default=True)
    rate_limit_config = models.JSONField(default=dict)
    terms_notes = models.TextField(blank=True)

    class Meta:
        db_table = "sources_source"
        ordering = ["name"]

    def __str__(self) -> str:
        return f"{self.name} ({self.code})"
