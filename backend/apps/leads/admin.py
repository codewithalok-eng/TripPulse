from django.contrib import admin

from apps.lead_scoring.models import LeadScoreReason

from .models import DuplicateGroup, LeadMatch


class LeadScoreReasonInline(admin.TabularInline):
    model = LeadScoreReason
    extra = 0
    readonly_fields = ("component_key", "points_awarded", "max_points", "explanation")


@admin.register(LeadMatch)
class LeadMatchAdmin(admin.ModelAdmin):
    list_display = (
        "hotel",
        "trip_package",
        "target_city_stop_type",
        "overnight_classification",
        "total_score",
        "priority_tier",
        "crm_status",
        "is_duplicate_secondary",
    )
    list_filter = (
        "priority_tier",
        "crm_status",
        "target_city_stop_type",
        "overnight_classification",
        "is_duplicate_secondary",
    )
    search_fields = ("hotel__name", "trip_package__package_name", "advertisement__canonical_url")
    readonly_fields = ("id", "created_at", "updated_at")
    inlines = [LeadScoreReasonInline]


@admin.register(DuplicateGroup)
class DuplicateGroupAdmin(admin.ModelAdmin):
    list_display = ("hotel", "group_fingerprint", "primary_lead", "resolution_status", "created_at")
    list_filter = ("resolution_status",)
