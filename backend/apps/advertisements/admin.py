from django.contrib import admin

from .models import Advertisement, AdvertisementVersion, CollectionRun


class AdvertisementVersionInline(admin.TabularInline):
    model = AdvertisementVersion
    extra = 0
    readonly_fields = ("id", "version_number", "title", "content_hash", "captured_at")


@admin.register(Advertisement)
class AdvertisementAdmin(admin.ModelAdmin):
    list_display = (
        "canonical_url",
        "source_domain",
        "availability_status",
        "last_collected_at",
        "first_seen_at",
    )
    list_filter = ("availability_status", "source")
    search_fields = ("canonical_url", "source_domain", "url_hash")
    readonly_fields = ("id", "url_hash", "latest_content_hash", "first_seen_at", "created_at", "updated_at")
    inlines = [AdvertisementVersionInline]


@admin.register(CollectionRun)
class CollectionRunAdmin(admin.ModelAdmin):
    list_display = ("target_url", "source", "status", "http_status", "retry_count", "collected_at")
    list_filter = ("status", "source")
    search_fields = ("target_url", "url_hash", "error_message")
    readonly_fields = ("id", "collected_at", "created_at", "updated_at")
