from rest_framework import serializers

from apps.advertisements.models import Advertisement, AdvertisementVersion, CollectionRun


class AdvertisementVersionSerializer(serializers.ModelSerializer):
    class Meta:
        model = AdvertisementVersion
        fields = (
            "id",
            "version_number",
            "title",
            "raw_content",
            "content_hash",
            "metadata",
            "captured_at",
        )
        read_only_fields = fields


class CollectionRunSerializer(serializers.ModelSerializer):
    source_code = serializers.CharField(source="source.code", read_only=True)

    class Meta:
        model = CollectionRun
        fields = (
            "id",
            "source_code",
            "target_url",
            "http_status",
            "status",
            "retry_count",
            "error_message",
            "collected_at",
        )
        read_only_fields = fields


class AdvertisementSummarySerializer(serializers.ModelSerializer):
    source_code = serializers.CharField(source="source.code", read_only=True)
    latest_title = serializers.SerializerMethodField()

    class Meta:
        model = Advertisement
        fields = (
            "id",
            "source_code",
            "canonical_url",
            "source_domain",
            "availability_status",
            "latest_title",
            "published_at",
            "first_seen_at",
            "last_collected_at",
        )
        read_only_fields = fields

    def get_latest_title(self, obj: Advertisement) -> str:
        versions = list(obj.versions.all())
        return versions[0].title if versions else ""


class AdvertisementDetailSerializer(AdvertisementSummarySerializer):
    versions = AdvertisementVersionSerializer(many=True, read_only=True)
    collection_runs = CollectionRunSerializer(many=True, read_only=True)

    class Meta(AdvertisementSummarySerializer.Meta):
        fields = AdvertisementSummarySerializer.Meta.fields + ("versions", "collection_runs")
