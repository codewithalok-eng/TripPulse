from rest_framework import serializers

from apps.sources.models import Source


class SourceSerializer(serializers.ModelSerializer):
    class Meta:
        model = Source
        fields = (
            "id",
            "code",
            "name",
            "source_type",
            "provider_key",
            "base_url",
            "is_active",
            "respects_robots_txt",
        )
        read_only_fields = fields
