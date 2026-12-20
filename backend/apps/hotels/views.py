from uuid import UUID

from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.hotels.filters import HotelProfileFilter
from apps.hotels.selectors import (
    get_hotel_for_organization,
    get_hotel_search_config,
    list_hotel_keywords,
    list_hotel_room_categories,
    list_hotels_for_organization,
)
from apps.hotels.serializers import (
    GeocodeAddressRequestSerializer,
    GeocodeAddressResponseSerializer,
    HotelKeywordCreateSerializer,
    HotelKeywordSerializer,
    HotelProfileCreateSerializer,
    HotelProfileSerializer,
    HotelProfileUpdateSerializer,
    HotelRoomCategoryCreateSerializer,
    HotelRoomCategorySerializer,
    HotelRoomCategoryUpdateSerializer,
    HotelSearchConfigurationSerializer,
    HotelSearchConfigurationUpsertSerializer,
)
from apps.hotels.services import (
    add_hotel_keyword,
    add_room_category,
    create_hotel,
    deactivate_hotel,
    delete_room_category,
    geocode_hotel_address,
    remove_hotel_keyword,
    update_hotel,
    update_room_category,
    upsert_search_configuration,
)
from apps.organizations.permissions import HasOrganizationPermission, IsOrganizationMember
from common.pagination import StandardPageNumberPagination


class GeocodeAddressView(APIView):
    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_org_permission = "hotels.manage"

    @extend_schema(
        request=GeocodeAddressRequestSerializer,
        responses={200: GeocodeAddressResponseSerializer},
    )
    def post(self, request: Request) -> Response:
        serializer = GeocodeAddressRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = geocode_hotel_address(address_query=serializer.validated_data["address_query"])
        if result is None:
            payload = {
                "found": False,
                "formatted_address": None,
                "city": None,
                "state": None,
                "country": None,
                "pin_code": None,
                "latitude": None,
                "longitude": None,
            }
        else:
            payload = {"found": True, **result.model_dump()}
        return Response(GeocodeAddressResponseSerializer(payload).data, status=status.HTTP_200_OK)


class HotelListCreateView(APIView):
    def get_permissions(self):
        if self.request.method == "POST":
            return [IsAuthenticated(), HasOrganizationPermission("hotels.manage")]
        return [IsAuthenticated(), IsOrganizationMember()]

    @extend_schema(responses={200: HotelProfileSerializer(many=True)})
    def get(self, request: Request) -> Response:
        queryset = list_hotels_for_organization(organization=request.organization)  # type: ignore[attr-defined]
        filtered = HotelProfileFilter(request.query_params, queryset=queryset).qs
        paginator = StandardPageNumberPagination()
        page = paginator.paginate_queryset(filtered, request, view=self)
        serializer = HotelProfileSerializer(page if page is not None else filtered, many=True)
        if page is not None:
            return paginator.get_paginated_response(serializer.data)
        return Response(serializer.data, status=status.HTTP_200_OK)

    @extend_schema(request=HotelProfileCreateSerializer, responses={201: HotelProfileSerializer})
    def post(self, request: Request) -> Response:
        serializer = HotelProfileCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        hotel = create_hotel(
            organization=request.organization,  # type: ignore[attr-defined]
            **serializer.validated_data,
        )
        return Response(HotelProfileSerializer(hotel).data, status=status.HTTP_201_CREATED)


class HotelDetailView(APIView):
    def get_permissions(self):
        if self.request.method in {"PUT", "PATCH", "DELETE"}:
            return [IsAuthenticated(), HasOrganizationPermission("hotels.manage")]
        return [IsAuthenticated(), IsOrganizationMember()]

    @extend_schema(responses={200: HotelProfileSerializer})
    def get(self, request: Request, hotel_id: UUID) -> Response:
        hotel = get_hotel_for_organization(
            organization=request.organization,  # type: ignore[attr-defined]
            hotel_id=hotel_id,
        )
        return Response(HotelProfileSerializer(hotel).data, status=status.HTTP_200_OK)

    @extend_schema(request=HotelProfileUpdateSerializer, responses={200: HotelProfileSerializer})
    def put(self, request: Request, hotel_id: UUID) -> Response:
        serializer = HotelProfileCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = {k: v for k, v in serializer.validated_data.items() if k != "auto_geocode"}
        hotel = update_hotel(
            organization=request.organization,  # type: ignore[attr-defined]
            hotel_id=hotel_id,
            **data,
        )
        return Response(HotelProfileSerializer(hotel).data, status=status.HTTP_200_OK)

    @extend_schema(request=HotelProfileUpdateSerializer, responses={200: HotelProfileSerializer})
    def patch(self, request: Request, hotel_id: UUID) -> Response:
        serializer = HotelProfileUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        hotel = update_hotel(
            organization=request.organization,  # type: ignore[attr-defined]
            hotel_id=hotel_id,
            **serializer.validated_data,
        )
        return Response(HotelProfileSerializer(hotel).data, status=status.HTTP_200_OK)

    @extend_schema(responses={200: HotelProfileSerializer})
    def delete(self, request: Request, hotel_id: UUID) -> Response:
        hotel = deactivate_hotel(
            organization=request.organization,  # type: ignore[attr-defined]
            hotel_id=hotel_id,
        )
        return Response(HotelProfileSerializer(hotel).data, status=status.HTTP_200_OK)


class HotelSearchConfigView(APIView):
    def get_permissions(self):
        if self.request.method in {"PUT", "PATCH"}:
            return [IsAuthenticated(), HasOrganizationPermission("hotels.manage")]
        return [IsAuthenticated(), IsOrganizationMember()]

    @extend_schema(responses={200: HotelSearchConfigurationSerializer})
    def get(self, request: Request, hotel_id: UUID) -> Response:
        config = get_hotel_search_config(
            organization=request.organization,  # type: ignore[attr-defined]
            hotel_id=hotel_id,
        )
        return Response(HotelSearchConfigurationSerializer(config).data, status=status.HTTP_200_OK)

    @extend_schema(
        request=HotelSearchConfigurationUpsertSerializer,
        responses={200: HotelSearchConfigurationSerializer},
    )
    def put(self, request: Request, hotel_id: UUID) -> Response:
        serializer = HotelSearchConfigurationUpsertSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        config = upsert_search_configuration(
            organization=request.organization,  # type: ignore[attr-defined]
            hotel_id=hotel_id,
            **serializer.validated_data,
        )
        return Response(HotelSearchConfigurationSerializer(config).data, status=status.HTTP_200_OK)


class HotelKeywordListCreateView(APIView):
    def get_permissions(self):
        if self.request.method == "POST":
            return [IsAuthenticated(), HasOrganizationPermission("hotels.manage")]
        return [IsAuthenticated(), IsOrganizationMember()]

    @extend_schema(responses={200: HotelKeywordSerializer(many=True)})
    def get(self, request: Request, hotel_id: UUID) -> Response:
        keywords = list_hotel_keywords(
            organization=request.organization,  # type: ignore[attr-defined]
            hotel_id=hotel_id,
        )
        return Response(HotelKeywordSerializer(keywords, many=True).data, status=status.HTTP_200_OK)

    @extend_schema(request=HotelKeywordCreateSerializer, responses={201: HotelKeywordSerializer})
    def post(self, request: Request, hotel_id: UUID) -> Response:
        serializer = HotelKeywordCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        kw = add_hotel_keyword(
            organization=request.organization,  # type: ignore[attr-defined]
            hotel_id=hotel_id,
            **serializer.validated_data,
        )
        return Response(HotelKeywordSerializer(kw).data, status=status.HTTP_201_CREATED)


class HotelKeywordDetailView(APIView):
    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_org_permission = "hotels.manage"

    def delete(self, request: Request, hotel_id: UUID, keyword_id: UUID) -> Response:
        remove_hotel_keyword(
            organization=request.organization,  # type: ignore[attr-defined]
            hotel_id=hotel_id,
            keyword_id=keyword_id,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class HotelRoomCategoryListCreateView(APIView):
    def get_permissions(self):
        if self.request.method == "POST":
            return [IsAuthenticated(), HasOrganizationPermission("hotels.manage")]
        return [IsAuthenticated(), IsOrganizationMember()]

    @extend_schema(responses={200: HotelRoomCategorySerializer(many=True)})
    def get(self, request: Request, hotel_id: UUID) -> Response:
        categories = list_hotel_room_categories(
            organization=request.organization,  # type: ignore[attr-defined]
            hotel_id=hotel_id,
        )
        return Response(
            HotelRoomCategorySerializer(categories, many=True).data,
            status=status.HTTP_200_OK,
        )

    @extend_schema(
        request=HotelRoomCategoryCreateSerializer,
        responses={201: HotelRoomCategorySerializer},
    )
    def post(self, request: Request, hotel_id: UUID) -> Response:
        serializer = HotelRoomCategoryCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        room_cat = add_room_category(
            organization=request.organization,  # type: ignore[attr-defined]
            hotel_id=hotel_id,
            **serializer.validated_data,
        )
        return Response(HotelRoomCategorySerializer(room_cat).data, status=status.HTTP_201_CREATED)


class HotelRoomCategoryDetailView(APIView):
    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_org_permission = "hotels.manage"

    @extend_schema(
        request=HotelRoomCategoryUpdateSerializer,
        responses={200: HotelRoomCategorySerializer},
    )
    def patch(self, request: Request, hotel_id: UUID, category_id: UUID) -> Response:
        serializer = HotelRoomCategoryUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        room_cat = update_room_category(
            organization=request.organization,  # type: ignore[attr-defined]
            hotel_id=hotel_id,
            category_id=category_id,
            **serializer.validated_data,
        )
        return Response(HotelRoomCategorySerializer(room_cat).data, status=status.HTTP_200_OK)

    def delete(self, request: Request, hotel_id: UUID, category_id: UUID) -> Response:
        delete_room_category(
            organization=request.organization,  # type: ignore[attr-defined]
            hotel_id=hotel_id,
            category_id=category_id,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)
