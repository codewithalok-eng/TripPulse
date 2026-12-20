from django.urls import path

from .views import RouteIntelligenceEvaluateView

app_name = "route_intelligence"

urlpatterns = [
    path("evaluate/", RouteIntelligenceEvaluateView.as_view(), name="evaluate"),
]
