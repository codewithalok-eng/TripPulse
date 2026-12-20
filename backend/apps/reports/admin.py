from django.contrib import admin

from .models import ReportExportJob


@admin.register(ReportExportJob)
class ReportExportJobAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "organization",
        "hotel",
        "requested_by",
        "status",
        "row_count",
        "file_name",
        "created_at",
    )
    list_filter = ("status",)
    readonly_fields = ("id", "file_path", "created_at", "updated_at", "completed_at")
