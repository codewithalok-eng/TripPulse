from django.contrib import admin

from .models import LeadActivity, LeadAssignment


@admin.register(LeadAssignment)
class LeadAssignmentAdmin(admin.ModelAdmin):
    list_display = ("lead_match", "assigned_to", "assigned_by", "is_current", "assigned_at")
    list_filter = ("is_current",)
    readonly_fields = ("id", "assigned_at", "created_at", "updated_at")


@admin.register(LeadActivity)
class LeadActivityAdmin(admin.ModelAdmin):
    list_display = (
        "lead_match",
        "actor",
        "activity_type",
        "contact_channel",
        "previous_status",
        "new_status",
        "booking_value",
        "occurred_at",
    )
    list_filter = ("activity_type", "contact_channel")
    readonly_fields = ("id", "occurred_at", "created_at", "updated_at")
