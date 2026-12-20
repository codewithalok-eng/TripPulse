from rest_framework import serializers

from apps.lead_scoring.models import LeadScoreReason
from apps.leads.models import LeadMatch
from apps.travel_intelligence.serializers import ExtractedContactSerializer, TripPackageSerializer


class LeadScoreReasonSerializer(serializers.ModelSerializer):
    class Meta:
        model = LeadScoreReason
        fields = (
            "component_key",
            "points_awarded",
            "max_points",
            "explanation",
            "evidence_refs",
        )
        read_only_fields = fields


class LeadMatchSummarySerializer(serializers.ModelSerializer):
    hotel_name = serializers.CharField(source="hotel.name", read_only=True)
    package_name = serializers.CharField(source="trip_package.package_name", read_only=True)
    origin_city = serializers.CharField(source="trip_package.origin_city", read_only=True)
    destination_city = serializers.CharField(source="trip_package.destination_city", read_only=True)
    departure_date = serializers.DateField(source="trip_package.departure_date", read_only=True)
    group_size = serializers.IntegerField(source="trip_package.group_size", read_only=True)
    source_url = serializers.URLField(source="advertisement.canonical_url", read_only=True)
    contacts = ExtractedContactSerializer(
        source="advertisement.ad_contacts", many=True, read_only=True
    )
    assigned_to_email = serializers.SerializerMethodField()

    class Meta:
        model = LeadMatch
        fields = (
            "id",
            "organization",
            "hotel",
            "hotel_name",
            "advertisement",
            "source_url",
            "package_name",
            "origin_city",
            "destination_city",
            "departure_date",
            "group_size",
            "target_city",
            "target_city_in_route",
            "target_city_stop_type",
            "date_match_status",
            "estimated_arrival_date",
            "overnight_classification",
            "total_score",
            "priority_tier",
            "crm_status",
            "assigned_to_email",
            "is_duplicate_secondary",
            "duplicate_group",
            "contacts",
            "created_at",
        )
        read_only_fields = fields

    def get_assigned_to_email(self, obj: LeadMatch) -> str:
        for assign in obj.assignments.all():
            if assign.is_current:
                return assign.assigned_to.email
        return ""


class LeadMatchDetailSerializer(LeadMatchSummarySerializer):
    trip_package = TripPackageSerializer(read_only=True)
    score_reasons = LeadScoreReasonSerializer(many=True, read_only=True)
    raw_content = serializers.CharField(
        source="trip_package.advertisement_version.raw_content", read_only=True
    )
    activities = serializers.SerializerMethodField()

    class Meta(LeadMatchSummarySerializer.Meta):
        fields = LeadMatchSummarySerializer.Meta.fields + (
            "route_evidence",
            "date_evidence",
            "estimated_departure_date",
            "overnight_evidence",
            "booking_value",
            "trip_package",
            "score_reasons",
            "activities",
            "raw_content",
        )

    def get_activities(self, obj: LeadMatch) -> list[dict]:
        return [
            {
                "id": str(act.id),
                "activity_type": act.activity_type,
                "contact_channel": act.contact_channel,
                "previous_status": act.previous_status,
                "new_status": act.new_status,
                "notes": act.notes,
                "booking_value": str(act.booking_value) if act.booking_value is not None else None,
                "actor_email": act.actor.email if act.actor else "",
                "occurred_at": act.occurred_at.isoformat(),
            }
            for act in obj.activities.all()[:25]
        ]


class RescoreHotelLeadsSerializer(serializers.Serializer):
    hotel_id = serializers.UUIDField()
