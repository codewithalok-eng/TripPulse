from django.contrib import admin

from .models import AuditLog


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("action", "entity_type", "entity_id", "organization", "actor", "created_at")
    list_filter = ("action", "entity_type")
    search_fields = ("action", "entity_type", "entity_id", "actor__email")
    readonly_fields = (
        "id",
        "organization",
        "actor",
        "action",
        "entity_type",
        "entity_id",
        "changes",
        "ip_address",
        "created_at",
        "updated_at",
    )
