from django.urls import path

from .views import (
    AdvertisementDetailView,
    AdvertisementListView,
    AdvertisementRecollectView,
)

app_name = "advertisements"

urlpatterns = [
    path("", AdvertisementListView.as_view(), name="advertisement-list"),
    path("<uuid:advertisement_id>/", AdvertisementDetailView.as_view(), name="advertisement-detail"),
    path(
        "<uuid:advertisement_id>/recollect/",
        AdvertisementRecollectView.as_view(),
        name="advertisement-recollect",
    ),
]
