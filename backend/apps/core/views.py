from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from .serializers import HealthCheckResponseSerializer
from .services import check_system_health


class HealthCheckView(APIView):
    """Readiness probe endpoint checking database and cache connectivity."""

    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(responses={200: HealthCheckResponseSerializer, 503: HealthCheckResponseSerializer})
    def get(self, request: Request) -> Response:
        payload = check_system_health()
        serializer = HealthCheckResponseSerializer(payload)
        http_status = (
            status.HTTP_200_OK
            if payload["status"] == "ok"
            else status.HTTP_503_SERVICE_UNAVAILABLE
        )
        return Response(serializer.data, status=http_status)
