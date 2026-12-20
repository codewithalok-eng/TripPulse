from rest_framework import serializers

from apps.contacts.models import AdvertisementContact, ContactMethod
from apps.travel_intelligence.models import (
    ExtractedFieldEvidence,
    ExtractionRun,
    ItineraryDay,
    ItineraryNight,
    TripPackage,
)


class ContactMethodSerializer(serializers.ModelSerializer):
    class Meta:
        model = ContactMethod
        fields = ("id", "method_type", "raw_value", "normalized_value", "is_valid")
        read_only_fields = fields


class ExtractedContactSerializer(serializers.ModelSerializer):
    company_name = serializers.CharField(source="contact.company_name", read_only=True)
    contact_person = serializers.CharField(source="contact.contact_person", read_only=True)
    website = serializers.URLField(source="contact.website", read_only=True)
    methods = ContactMethodSerializer(source="contact.methods", many=True, read_only=True)

    class Meta:
        model = AdvertisementContact
        fields = (
            "id",
            "company_name",
            "contact_person",
            "website",
            "evidence_text",
            "confidence",
            "methods",
        )
        read_only_fields = fields


class ItineraryDaySerializer(serializers.ModelSerializer):
    class Meta:
        model = ItineraryDay
        fields = ("day_number", "calendar_date", "from_city", "to_city", "summary")
        read_only_fields = fields


class ItineraryNightSerializer(serializers.ModelSerializer):
    class Meta:
        model = ItineraryNight
        fields = ("night_number", "city_name", "accommodation_status", "evidence_text")
        read_only_fields = fields


class TripPackageSerializer(serializers.ModelSerializer):
    itinerary_days = ItineraryDaySerializer(many=True, read_only=True)
    itinerary_nights = ItineraryNightSerializer(many=True, read_only=True)

    class Meta:
        model = TripPackage
        fields = (
            "id",
            "package_name",
            "origin_city",
            "destination_city",
            "advertised_route",
            "departure_date",
            "return_date",
            "duration_days",
            "duration_nights",
            "group_size",
            "package_price",
            "currency",
            "transport_details",
            "itinerary_days",
            "itinerary_nights",
        )
        read_only_fields = fields


class ExtractedFieldEvidenceSerializer(serializers.ModelSerializer):
    class Meta:
        model = ExtractedFieldEvidence
        fields = (
            "field_name",
            "extracted_value",
            "evidence_text",
            "source_url",
            "confidence",
            "validation_status",
            "extracted_at",
        )
        read_only_fields = fields


class ExtractionRunSerializer(serializers.ModelSerializer):
    version_number = serializers.IntegerField(
        source="advertisement_version.version_number", read_only=True
    )
    trip_package = TripPackageSerializer(read_only=True)
    field_evidences = ExtractedFieldEvidenceSerializer(many=True, read_only=True)
    extracted_contacts = ExtractedContactSerializer(many=True, read_only=True)

    class Meta:
        model = ExtractionRun
        fields = (
            "id",
            "advertisement_version",
            "version_number",
            "provider_name",
            "model_name",
            "prompt_version",
            "status",
            "input_tokens",
            "output_tokens",
            "estimated_cost_usd",
            "error_message",
            "executed_at",
            "trip_package",
            "field_evidences",
            "extracted_contacts",
        )
        read_only_fields = fields


class TriggerExtractionSerializer(serializers.Serializer):
    prompt_version = serializers.CharField(max_length=32, default="v1")
    force_rerun = serializers.BooleanField(default=False)
