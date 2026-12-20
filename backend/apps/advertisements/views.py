from uuid import UUID

from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.advertisements.filters import AdvertisementFilter
from apps.advertisements.selectors import (
    get_advertisement_for_organization,
    list_advertisements_for_organization,
)
from apps.advertisements.serializers import (
    AdvertisementDetailSerializer,
    AdvertisementSummarySerializer,
)
from apps.advertisements.tasks import collect_advertisement_url_task
from apps.organizations.permissions import HasOrganizationPermission, IsOrganizationMember
from common.pagination import StandardPageNumberPagination


class AdvertisementListView(APIView):
    permission_classes = [IsAuthenticated, IsOrganizationMember]

    @extend_schema(responses={200: AdvertisementSummarySerializer(many=True)})
    def get(self, request: Request) -> Response:
        qs = list_advertisements_for_organization(organization=request.organization)  # type: ignore[attr-defined]
        filtered = AdvertisementFilter(request.query_params, queryset=qs).qs.distinct()
        paginator = StandardPageNumberPagination()
        page = paginator.paginate_queryset(filtered, request, view=self)
        serializer = AdvertisementSummarySerializer(page if page is not None else filtered, many=True)
        if page is not None:
            return paginator.get_paginated_response(serializer.data)
        return Response(serializer.data, status=status.HTTP_200_OK)


class AdvertisementDetailView(APIView):
    permission_classes = [IsAuthenticated, IsOrganizationMember]

    @extend_schema(responses={200: AdvertisementDetailSerializer})
    def get(self, request: Request, advertisement_id: UUID) -> Response:
        ad = get_advertisement_for_organization(
            organization=request.organization,  # type: ignore[attr-defined]
            advertisement_id=advertisement_id,
        )
        return Response(AdvertisementDetailSerializer(ad).data, status=status.HTTP_200_OK)


class AdvertisementRecollectView(APIView):
    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_org_permission = "search.manage"

    @extend_schema(responses={202: AdvertisementDetailSerializer})
    def post(self, request: Request, advertisement_id: UUID) -> Response:
        ad = get_advertisement_for_organization(
            organization=request.organization,  # type: ignore[attr-defined]
            advertisement_id=advertisement_id,
        )
        collect_advertisement_url_task.delay(str(ad.id))
        refreshed = get_advertisement_for_organization(
            organization=request.organization,  # type: ignore[attr-defined]
            advertisement_id=ad.id,
        )
        return Response(
            AdvertisementDetailSerializer(refreshed).data,
            status=status.HTTP_202_ACCEPTED,
        )
