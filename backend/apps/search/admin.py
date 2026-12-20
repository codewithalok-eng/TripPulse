from django.contrib import admin

from .models import SearchJob, SearchQuery, SearchResult


@admin.register(SearchJob)
class SearchJobAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "hotel",
        "organization",
        "trigger_type",
        "status",
        "executed_queries",
        "total_queries",
        "total_results",
        "created_at",
    )
    list_filter = ("status", "trigger_type")
    search_fields = ("hotel__name", "organization__name", "idempotency_key")
    readonly_fields = ("id", "created_at", "updated_at")


@admin.register(SearchQuery)
class SearchQueryAdmin(admin.ModelAdmin):
    list_display = ("query_text", "query_strategy", "source", "status", "result_count")
    list_filter = ("status", "query_strategy", "source")
    search_fields = ("query_text",)


@admin.register(SearchResult)
class SearchResultAdmin(admin.ModelAdmin):
    list_display = ("title_snippet", "source_domain", "rank_position", "search_job", "created_at")
    search_fields = ("title_snippet", "canonical_url", "source_domain")
