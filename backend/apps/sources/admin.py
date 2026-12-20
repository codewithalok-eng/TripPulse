from django.contrib import admin

from .models import Source


@admin.register(Source)
class SourceAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "source_type", "provider_key", "is_active", "respects_robots_txt")
    list_filter = ("source_type", "is_active", "respects_robots_txt")
    search_fields = ("code", "name", "provider_key")
    readonly_fields = ("id", "created_at", "updated_at")
