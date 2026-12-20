from django.urls import path

from .views import AdvertisementExtractionListView, TriggerAdvertisementExtractionView

app_name = "travel_intelligence"

urlpatterns = [
    path(
        "advertisements/<uuid:advertisement_id>/extractions/",
        AdvertisementExtractionListView.as_view(),
        name="advertisement-extractions",
    ),
    path(
        "advertisements/<uuid:advertisement_id>/extract/",
        TriggerAdvertisementExtractionView.as_view(),
        name="advertisement-extract",
    ),
]
