from django.urls import path

from .views import (
    GeocodeAddressView,
    HotelDetailView,
    HotelKeywordDetailView,
    HotelKeywordListCreateView,
    HotelListCreateView,
    HotelRoomCategoryDetailView,
    HotelRoomCategoryListCreateView,
    HotelSearchConfigView,
)

app_name = "hotels"

urlpatterns = [
    path("geocode/", GeocodeAddressView.as_view(), name="geocode-address"),
    path("", HotelListCreateView.as_view(), name="hotel-list-create"),
    path("<uuid:hotel_id>/", HotelDetailView.as_view(), name="hotel-detail"),
    path(
        "<uuid:hotel_id>/search-config/",
        HotelSearchConfigView.as_view(),
        name="hotel-search-config",
    ),
    path(
        "<uuid:hotel_id>/keywords/",
        HotelKeywordListCreateView.as_view(),
        name="hotel-keywords",
    ),
    path(
        "<uuid:hotel_id>/keywords/<uuid:keyword_id>/",
        HotelKeywordDetailView.as_view(),
        name="hotel-keyword-detail",
    ),
    path(
        "<uuid:hotel_id>/room-categories/",
        HotelRoomCategoryListCreateView.as_view(),
        name="hotel-room-categories",
    ),
    path(
        "<uuid:hotel_id>/room-categories/<uuid:category_id>/",
        HotelRoomCategoryDetailView.as_view(),
        name="hotel-room-category-detail",
    ),
]
