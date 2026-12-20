from rest_framework import serializers


class RouteIntelligenceEvaluateRequestSerializer(serializers.Serializer):
    hotel_id = serializers.UUIDField()
    trip_package_id = serializers.UUIDField()


class RouteIntelligenceEvaluateResponseSerializer(serializers.Serializer):
    target_city = serializers.CharField()
    target_city_in_route = serializers.BooleanField()
    target_city_stop_type = serializers.CharField()
    route_evidence = serializers.CharField()
    date_match_status = serializers.CharField()
    estimated_arrival_date = serializers.DateField(allow_null=True)
    estimated_departure_date = serializers.DateField(allow_null=True)
    date_evidence = serializers.CharField()
    overnight_classification = serializers.CharField()
    overnight_evidence = serializers.CharField()
