from rest_framework import serializers


class HealthCheckResponseSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=["ok", "degraded"])
    database = serializers.CharField()
    cache = serializers.CharField()
    version = serializers.CharField()
