from rest_framework import serializers

from apps.crm.models import ContactChannel, LeadActivity, LeadActivityType, LeadAssignment
from apps.leads.models import LeadCRMStatus


class LeadAssignmentSerializer(serializers.ModelSerializer):
    assigned_to_email = serializers.EmailField(source="assigned_to.email", read_only=True)
    assigned_to_name = serializers.CharField(source="assigned_to.full_name", read_only=True)
    assigned_by_email = serializers.EmailField(source="assigned_by.email", read_only=True)

    class Meta:
        model = LeadAssignment
        fields = (
            "id",
            "assigned_to",
            "assigned_to_email",
            "assigned_to_name",
            "assigned_by_email",
            "is_current",
            "assigned_at",
        )
        read_only_fields = fields


class LeadActivitySerializer(serializers.ModelSerializer):
    actor_email = serializers.EmailField(source="actor.email", read_only=True, default="")
    actor_name = serializers.CharField(source="actor.full_name", read_only=True, default="")

    class Meta:
        model = LeadActivity
        fields = (
            "id",
            "activity_type",
            "contact_channel",
            "previous_status",
            "new_status",
            "notes",
            "booking_value",
            "actor_email",
            "actor_name",
            "occurred_at",
        )
        read_only_fields = fields


class LeadStatusUpdateSerializer(serializers.Serializer):
    crm_status = serializers.ChoiceField(choices=LeadCRMStatus.choices)
    notes = serializers.CharField(required=False, allow_blank=True, default="")
    booking_value = serializers.DecimalField(
        max_digits=12, decimal_places=2, required=False, allow_null=True, default=None
    )


class LeadAssignRequestSerializer(serializers.Serializer):
    assigned_to = serializers.UUIDField()


class LeadActivityCreateSerializer(serializers.Serializer):
    activity_type = serializers.ChoiceField(
        choices=[
            (LeadActivityType.NOTE, "Internal Note"),
            (LeadActivityType.CONTACT_ATTEMPT, "Contact Attempt"),
        ]
    )
    contact_channel = serializers.ChoiceField(
        choices=ContactChannel.choices,
        required=False,
        allow_blank=True,
        default="",
    )
    notes = serializers.CharField()


class SalesPerformanceRowSerializer(serializers.Serializer):
    user_id = serializers.UUIDField()
    email = serializers.EmailField()
    full_name = serializers.CharField()
    role_code = serializers.CharField()
    assigned_leads = serializers.IntegerField()
    contact_attempts = serializers.IntegerField()
    notes_logged = serializers.IntegerField()
    confirmed_bookings = serializers.IntegerField()
    confirmed_booking_value = serializers.CharField()
    conversion_rate = serializers.FloatField()
