from rest_framework import serializers

from apps.reports.models import ReportExportJob


class OverviewSummarySerializer(serializers.Serializer):
    total_advertisements_discovered = serializers.IntegerField()
    relevant_advertisements = serializers.IntegerField()
    total_leads = serializers.IntegerField()
    qualified_leads = serializers.IntegerField()
    high_priority_leads = serializers.IntegerField()
    leads_with_phone = serializers.IntegerField()
    leads_with_email = serializers.IntegerField()
    potential_overnight_stays = serializers.IntegerField()
    confirmed_overnight_stays = serializers.IntegerField()
    confirmed_bookings = serializers.IntegerField()
    lead_conversion_rate = serializers.FloatField()
    total_booking_value = serializers.CharField()


class HotelWiseReportRowSerializer(OverviewSummarySerializer):
    hotel_id = serializers.UUIDField()
    hotel_name = serializers.CharField()
    city = serializers.CharField()
    state = serializers.CharField()


class DailySummaryRowSerializer(serializers.Serializer):
    date = serializers.DateField()
    ads_discovered = serializers.IntegerField()
    total_leads = serializers.IntegerField()
    qualified_leads = serializers.IntegerField()
    high_priority_leads = serializers.IntegerField()
    confirmed_bookings = serializers.IntegerField()


class ReportExportCreateSerializer(serializers.Serializer):
    hotel = serializers.UUIDField(required=False, allow_null=True)
    priority_tier = serializers.CharField(required=False, allow_blank=True)
    crm_status = serializers.CharField(required=False, allow_blank=True)
    overnight_classification = serializers.CharField(required=False, allow_blank=True)
    target_city_stop_type = serializers.CharField(required=False, allow_blank=True)
    min_score = serializers.IntegerField(min_value=0, max_value=100, required=False)
    has_phone = serializers.BooleanField(required=False)
    has_email = serializers.BooleanField(required=False)
    hide_duplicates = serializers.BooleanField(required=False, default=True)


class ReportExportJobSerializer(serializers.ModelSerializer):
    hotel_name = serializers.CharField(source="hotel.name", read_only=True, default="")
    requested_by_email = serializers.EmailField(
        source="requested_by.email", read_only=True, default=""
    )

    class Meta:
        model = ReportExportJob
        fields = (
            "id",
            "organization",
            "hotel",
            "hotel_name",
            "requested_by_email",
            "status",
            "filters_payload",
            "row_count",
            "file_name",
            "error_message",
            "completed_at",
            "created_at",
        )
        read_only_fields = fields
