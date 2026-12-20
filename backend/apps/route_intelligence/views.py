from dataclasses import asdict

from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.advertisements.selectors import list_advertisements_for_organization
from apps.hotels.selectors import get_hotel_for_organization
from apps.organizations.permissions import IsOrganizationMember
from apps.route_intelligence.serializers import (
    RouteIntelligenceEvaluateRequestSerializer,
    RouteIntelligenceEvaluateResponseSerializer,
)
from apps.route_intelligence.services import evaluate_trip_package_for_hotel
from apps.travel_intelligence.models import TripPackage


class RouteIntelligenceEvaluateView(APIView):
    permission_classes = [IsAuthenticated, IsOrganizationMember]

    @extend_schema(
        request=RouteIntelligenceEvaluateRequestSerializer,
        responses={200: RouteIntelligenceEvaluateResponseSerializer},
    )
    def post(self, request: Request) -> Response:
        serializer = RouteIntelligenceEvaluateRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        hotel = get_hotel_for_organization(
            organization=request.organization,  # type: ignore[attr-defined]
            hotel_id=serializer.validated_data["hotel_id"],
        )

        org_ads = list_advertisements_for_organization(organization=request.organization)  # type: ignore[attr-defined]
        pkg = (
            TripPackage.objects.select_related("advertisement_version__advertisement")
            .prefetch_related("itinerary_days", "itinerary_nights", "route_stops")
            .filter(
                id=serializer.validated_data["trip_package_id"],
                advertisement_version__advertisement__in=org_ads,
            )
            .first()
        )
        if pkg is None:
            raise NotFound("Trip package not found for this organization.")

        result = evaluate_trip_package_for_hotel(trip_package=pkg, hotel=hotel)
        return Response(
            RouteIntelligenceEvaluateResponseSerializer(asdict(result)).data,
            status=status.HTTP_200_OK,
        )
