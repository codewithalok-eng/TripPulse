from uuid import UUID

from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.advertisements.selectors import get_advertisement_for_organization
from apps.organizations.permissions import HasOrganizationPermission, IsOrganizationMember
from apps.travel_intelligence.selectors import list_extractions_for_advertisement
from apps.travel_intelligence.serializers import (
    ExtractionRunSerializer,
    TriggerExtractionSerializer,
)
from apps.travel_intelligence.services import extract_advertisement_version


class AdvertisementExtractionListView(APIView):
    permission_classes = [IsAuthenticated, IsOrganizationMember]

    @extend_schema(responses={200: ExtractionRunSerializer(many=True)})
    def get(self, request: Request, advertisement_id: UUID) -> Response:
        runs = list_extractions_for_advertisement(
            organization=request.organization,  # type: ignore[attr-defined]
            advertisement_id=advertisement_id,
        )
        return Response(ExtractionRunSerializer(runs, many=True).data, status=status.HTTP_200_OK)


class TriggerAdvertisementExtractionView(APIView):
    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_org_permission = "search.manage"

    @extend_schema(request=TriggerExtractionSerializer, responses={200: ExtractionRunSerializer})
    def post(self, request: Request, advertisement_id: UUID) -> Response:
        serializer = TriggerExtractionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        ad = get_advertisement_for_organization(
            organization=request.organization,  # type: ignore[attr-defined]
            advertisement_id=advertisement_id,
        )
        latest_ver = ad.versions.order_by("-version_number").first()
        if latest_ver is None:
            raise NotFound("No collected content version exists yet for this advertisement.")

        run = extract_advertisement_version(
            advertisement_version_id=latest_ver.id,
            prompt_version=serializer.validated_data["prompt_version"],
            force_rerun=serializer.validated_data["force_rerun"],
        )
        return Response(ExtractionRunSerializer(run).data, status=status.HTTP_200_OK)
