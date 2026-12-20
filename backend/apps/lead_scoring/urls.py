from django.urls import path

from .views import HotelScoringConfigView, OrgDefaultScoringConfigView

app_name = "lead_scoring"

urlpatterns = [
    path("config/", OrgDefaultScoringConfigView.as_view(), name="org-scoring-config"),
    path("configs/<uuid:hotel_id>/", HotelScoringConfigView.as_view(), name="hotel-scoring-config"),
]
