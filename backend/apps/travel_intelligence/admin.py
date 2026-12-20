from django.contrib import admin

from .models import (
    ExtractedFieldEvidence,
    ExtractionRun,
    ItineraryDay,
    ItineraryNight,
    TripPackage,
)


class ExtractedFieldEvidenceInline(admin.TabularInline):
    model = ExtractedFieldEvidence
    extra = 0
    readonly_fields = ("field_name", "extracted_value", "evidence_text", "confidence", "validation_status")


class ItineraryDayInline(admin.TabularInline):
    model = ItineraryDay
    extra = 0


class ItineraryNightInline(admin.TabularInline):
    model = ItineraryNight
    extra = 0


@admin.register(ExtractionRun)
class ExtractionRunAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "advertisement_version",
        "provider_name",
        "model_name",
        "prompt_version",
        "status",
        "input_tokens",
        "output_tokens",
        "executed_at",
    )
    list_filter = ("status", "provider_name", "prompt_version")
    readonly_fields = ("id", "raw_structured_output", "executed_at", "created_at", "updated_at")
    inlines = [ExtractedFieldEvidenceInline]


@admin.register(TripPackage)
class TripPackageAdmin(admin.ModelAdmin):
    list_display = (
        "package_name",
        "origin_city",
        "destination_city",
        "departure_date",
        "group_size",
        "duration_days",
        "duration_nights",
    )
    search_fields = ("package_name", "origin_city", "destination_city")
    readonly_fields = ("id", "created_at", "updated_at")
    inlines = [ItineraryDayInline, ItineraryNightInline]
