from django.contrib import admin

from .models import CityAlias, RouteStop


@admin.register(CityAlias)
class CityAliasAdmin(admin.ModelAdmin):
    list_display = ("alias_name", "canonical_city", "state", "country", "latitude", "longitude")
    list_filter = ("state", "country")
    search_fields = ("alias_name", "canonical_city", "state")


@admin.register(RouteStop)
class RouteStopAdmin(admin.ModelAdmin):
    list_display = ("trip_package", "sequence_order", "raw_city_name", "normalized_city", "stop_role")
    list_filter = ("stop_role", "state")
    search_fields = ("raw_city_name", "normalized_city")
