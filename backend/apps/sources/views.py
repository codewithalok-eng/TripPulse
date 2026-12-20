from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.sources.models import Source
from apps.sources.serializers import SourceSerializer


class SourceListView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: SourceSerializer(many=True)})
    def get(self, request: Request) -> Response:
        sources = Source.objects.filter(is_active=True).order_by("name")
        return Response(SourceSerializer(sources, many=True).data, status=status.HTTP_200_OK)
