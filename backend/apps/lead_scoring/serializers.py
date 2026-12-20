from rest_framework import serializers

from apps.lead_scoring.models import LeadScoringConfig


class LeadScoringConfigSerializer(serializers.ModelSerializer):
    total_max_points = serializers.IntegerField(read_only=True)

    class Meta:
        model = LeadScoringConfig
        fields = (
            "id",
            "organization",
            "hotel",
            "weight_city_inclusion",
            "weight_date_overlap",
            "weight_overnight_stay",
            "weight_group_size",
            "weight_contact_info",
            "weight_freshness",
            "weight_confidence",
            "total_max_points",
            "high_priority_min",
            "qualified_min",
            "potential_min",
            "is_active",
            "updated_at",
        )
        read_only_fields = ("id", "organization", "hotel", "total_max_points", "updated_at")


class LeadScoringConfigUpsertSerializer(serializers.Serializer):
    weight_city_inclusion = serializers.IntegerField(min_value=0, max_value=100, required=False)
    weight_date_overlap = serializers.IntegerField(min_value=0, max_value=100, required=False)
    weight_overnight_stay = serializers.IntegerField(min_value=0, max_value=100, required=False)
    weight_group_size = serializers.IntegerField(min_value=0, max_value=100, required=False)
    weight_contact_info = serializers.IntegerField(min_value=0, max_value=100, required=False)
    weight_freshness = serializers.IntegerField(min_value=0, max_value=100, required=False)
    weight_confidence = serializers.IntegerField(min_value=0, max_value=100, required=False)
    high_priority_min = serializers.IntegerField(min_value=1, max_value=100, required=False)
    qualified_min = serializers.IntegerField(min_value=1, max_value=100, required=False)
    potential_min = serializers.IntegerField(min_value=1, max_value=100, required=False)
    is_active = serializers.BooleanField(required=False)
