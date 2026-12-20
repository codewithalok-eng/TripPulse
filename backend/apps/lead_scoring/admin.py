from django.contrib import admin

from .models import LeadScoreReason, LeadScoringConfig


@admin.register(LeadScoringConfig)
class LeadScoringConfigAdmin(admin.ModelAdmin):
    list_display = (
        "organization",
        "hotel",
        "weight_city_inclusion",
        "weight_overnight_stay",
        "weight_date_overlap",
        "high_priority_min",
        "is_active",
    )
    readonly_fields = ("id", "created_at", "updated_at")


@admin.register(LeadScoreReason)
class LeadScoreReasonAdmin(admin.ModelAdmin):
    list_display = ("lead_match", "component_key", "points_awarded", "max_points")
    list_filter = ("component_key",)
