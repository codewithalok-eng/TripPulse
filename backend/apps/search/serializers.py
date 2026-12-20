from rest_framework import serializers

from apps.search.models import SearchJob, SearchQuery, SearchResult


class SearchQuerySerializer(serializers.ModelSerializer):
    source_code = serializers.CharField(source="source.code", read_only=True)

    class Meta:
        model = SearchQuery
        fields = (
            "id",
            "source_code",
            "query_text",
            "query_strategy",
            "status",
            "result_count",
            "error_message",
            "executed_at",
        )
        read_only_fields = fields


class SearchResultSerializer(serializers.ModelSerializer):
    source_code = serializers.CharField(source="source.code", read_only=True)

    class Meta:
        model = SearchResult
        fields = (
            "id",
            "source_code",
            "advertisement",
            "result_url",
            "canonical_url",
            "url_hash",
            "rank_position",
            "title_snippet",
            "description_snippet",
            "source_domain",
            "published_at",
            "created_at",
        )
        read_only_fields = fields


class SearchJobSummarySerializer(serializers.ModelSerializer):
    hotel_name = serializers.CharField(source="hotel.name", read_only=True)
    hotel_city = serializers.CharField(source="hotel.city", read_only=True)

    class Meta:
        model = SearchJob
        fields = (
            "id",
            "organization",
            "hotel",
            "hotel_name",
            "hotel_city",
            "trigger_type",
            "status",
            "total_queries",
            "executed_queries",
            "total_results",
            "error_message",
            "started_at",
            "completed_at",
            "created_at",
        )
        read_only_fields = fields


class SearchJobDetailSerializer(SearchJobSummarySerializer):
    queries = SearchQuerySerializer(many=True, read_only=True)
    results = SearchResultSerializer(many=True, read_only=True)

    class Meta(SearchJobSummarySerializer.Meta):
        fields = SearchJobSummarySerializer.Meta.fields + ("queries", "results")


class SearchJobCreateSerializer(serializers.Serializer):
    hotel_id = serializers.UUIDField()
    source_codes = serializers.ListField(
        child=serializers.CharField(max_length=64),
        required=False,
        default=list,
    )
    max_queries = serializers.IntegerField(min_value=1, max_value=25, default=10)
