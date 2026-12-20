import django_filters

from apps.contacts.models import ContactMethodType
from apps.leads.models import LeadMatch


class LeadMatchFilter(django_filters.FilterSet):
    hotel = django_filters.UUIDFilter(field_name="hotel_id")
    priority_tier = django_filters.CharFilter(field_name="priority_tier", lookup_expr="iexact")
    crm_status = django_filters.CharFilter(field_name="crm_status", lookup_expr="iexact")
    overnight_classification = django_filters.CharFilter(
        field_name="overnight_classification", lookup_expr="iexact"
    )
    target_city_stop_type = django_filters.CharFilter(
        field_name="target_city_stop_type", lookup_expr="iexact"
    )
    date_match_status = django_filters.CharFilter(
        field_name="date_match_status", lookup_expr="iexact"
    )
    min_score = django_filters.NumberFilter(field_name="total_score", lookup_expr="gte")
    hide_duplicates = django_filters.BooleanFilter(method="filter_hide_duplicates")
    has_phone = django_filters.BooleanFilter(method="filter_has_phone")
    has_email = django_filters.BooleanFilter(method="filter_has_email")

    class Meta:
        model = LeadMatch
        fields = (
            "hotel",
            "priority_tier",
            "crm_status",
            "overnight_classification",
            "target_city_stop_type",
            "date_match_status",
            "min_score",
        )

    def filter_hide_duplicates(self, queryset, name, value):
        if value is True:
            return queryset.filter(is_duplicate_secondary=False)
        return queryset

    def filter_has_phone(self, queryset, name, value):
        if value is True:
            return queryset.filter(
                advertisement__ad_contacts__contact__methods__method_type__in=[
                    ContactMethodType.PHONE,
                    ContactMethodType.WHATSAPP,
                ],
                advertisement__ad_contacts__contact__methods__is_valid=True,
            ).distinct()
        return queryset

    def filter_has_email(self, queryset, name, value):
        if value is True:
            return queryset.filter(
                advertisement__ad_contacts__contact__methods__method_type=ContactMethodType.EMAIL,
                advertisement__ad_contacts__contact__methods__is_valid=True,
            ).distinct()
        return queryset
