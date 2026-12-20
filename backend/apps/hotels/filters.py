import django_filters

from apps.hotels.models import HotelProfile


class HotelProfileFilter(django_filters.FilterSet):
    city = django_filters.CharFilter(field_name="city", lookup_expr="iexact")
    state = django_filters.CharFilter(field_name="state", lookup_expr="iexact")
    country = django_filters.CharFilter(field_name="country", lookup_expr="iexact")
    category = django_filters.CharFilter(field_name="category", lookup_expr="iexact")
    is_active = django_filters.BooleanFilter(field_name="is_active")
    min_capacity = django_filters.NumberFilter(field_name="max_group_capacity", lookup_expr="gte")

    class Meta:
        model = HotelProfile
        fields = ("city", "state", "country", "category", "is_active", "min_capacity")
