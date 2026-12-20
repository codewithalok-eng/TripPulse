from rest_framework import serializers

from apps.hotels.models import (
    HotelCategory,
    HotelKeyword,
    HotelProfile,
    HotelRoomCategory,
    HotelSearchConfiguration,
    KeywordCategory,
)


class GeocodeAddressRequestSerializer(serializers.Serializer):
    address_query = serializers.CharField(max_length=400)


class GeocodeAddressResponseSerializer(serializers.Serializer):
    found = serializers.BooleanField()
    formatted_address = serializers.CharField(allow_null=True)
    city = serializers.CharField(allow_null=True)
    state = serializers.CharField(allow_null=True)
    country = serializers.CharField(allow_null=True)
    pin_code = serializers.CharField(allow_null=True)
    latitude = serializers.DecimalField(max_digits=9, decimal_places=6, allow_null=True)
    longitude = serializers.DecimalField(max_digits=9, decimal_places=6, allow_null=True)


class HotelRoomCategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = HotelRoomCategory
        fields = (
            "id",
            "name",
            "room_count",
            "max_occupancy_per_room",
            "base_tariff_inr",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")


class HotelRoomCategoryCreateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=120)
    room_count = serializers.IntegerField(min_value=1)
    max_occupancy_per_room = serializers.IntegerField(min_value=1, default=2)
    base_tariff_inr = serializers.DecimalField(
        max_digits=10, decimal_places=2, required=False, allow_null=True
    )


class HotelRoomCategoryUpdateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=120, required=False)
    room_count = serializers.IntegerField(min_value=1, required=False)
    max_occupancy_per_room = serializers.IntegerField(min_value=1, required=False)
    base_tariff_inr = serializers.DecimalField(
        max_digits=10, decimal_places=2, required=False, allow_null=True
    )


class HotelKeywordSerializer(serializers.ModelSerializer):
    class Meta:
        model = HotelKeyword
        fields = ("id", "keyword", "category", "is_active", "created_at")
        read_only_fields = ("id", "created_at")


class HotelKeywordCreateSerializer(serializers.Serializer):
    keyword = serializers.CharField(max_length=150)
    category = serializers.ChoiceField(
        choices=KeywordCategory.choices,
        default=KeywordCategory.CUSTOM,
    )
    is_active = serializers.BooleanField(default=True)


class HotelSearchConfigurationSerializer(serializers.ModelSerializer):
    class Meta:
        model = HotelSearchConfiguration
        fields = (
            "id",
            "target_start_date",
            "target_end_date",
            "min_group_size",
            "max_group_size",
            "nearby_cities",
            "travel_categories",
            "preferred_sources",
            "schedule_cron",
            "is_auto_search_enabled",
            "updated_at",
        )
        read_only_fields = ("id", "updated_at")


class HotelSearchConfigurationUpsertSerializer(serializers.Serializer):
    target_start_date = serializers.DateField()
    target_end_date = serializers.DateField()
    min_group_size = serializers.IntegerField(min_value=1, default=1)
    max_group_size = serializers.IntegerField(min_value=1, default=50)
    nearby_cities = serializers.ListField(
        child=serializers.CharField(max_length=120), required=False, default=list
    )
    travel_categories = serializers.ListField(
        child=serializers.CharField(max_length=80), required=False, default=list
    )
    preferred_sources = serializers.ListField(
        child=serializers.CharField(max_length=80), required=False, default=list
    )
    schedule_cron = serializers.CharField(max_length=100, default="0 6 * * *")
    is_auto_search_enabled = serializers.BooleanField(default=True)


class HotelProfileSerializer(serializers.ModelSerializer):
    room_categories = HotelRoomCategorySerializer(many=True, read_only=True)
    keywords = HotelKeywordSerializer(many=True, read_only=True)
    search_configuration = HotelSearchConfigurationSerializer(read_only=True)

    class Meta:
        model = HotelProfile
        fields = (
            "id",
            "organization",
            "name",
            "category",
            "address_line",
            "city",
            "state",
            "country",
            "pin_code",
            "latitude",
            "longitude",
            "location_verified",
            "nearby_landmark",
            "website",
            "business_phone",
            "contact_email",
            "total_rooms",
            "max_group_capacity",
            "description",
            "is_active",
            "room_categories",
            "keywords",
            "search_configuration",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "organization", "location_verified", "created_at", "updated_at")


class HotelProfileCreateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=200)
    category = serializers.ChoiceField(choices=HotelCategory.choices, default=HotelCategory.BUSINESS)
    address_line = serializers.CharField(max_length=255)
    city = serializers.CharField(max_length=120)
    state = serializers.CharField(max_length=120)
    country = serializers.CharField(max_length=100, default="India")
    pin_code = serializers.CharField(max_length=20, required=False, allow_blank=True, default="")
    latitude = serializers.DecimalField(
        max_digits=9, decimal_places=6, required=False, allow_null=True, default=None
    )
    longitude = serializers.DecimalField(
        max_digits=9, decimal_places=6, required=False, allow_null=True, default=None
    )
    nearby_landmark = serializers.CharField(
        max_length=255, required=False, allow_blank=True, default=""
    )
    website = serializers.URLField(max_length=300, required=False, allow_blank=True, default="")
    business_phone = serializers.CharField(
        max_length=32, required=False, allow_blank=True, default=""
    )
    contact_email = serializers.EmailField(
        max_length=255, required=False, allow_blank=True, default=""
    )
    total_rooms = serializers.IntegerField(min_value=1)
    max_group_capacity = serializers.IntegerField(min_value=1)
    description = serializers.CharField(required=False, allow_blank=True, default="")
    auto_geocode = serializers.BooleanField(required=False, default=False)


class HotelProfileUpdateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=200, required=False)
    category = serializers.ChoiceField(choices=HotelCategory.choices, required=False)
    address_line = serializers.CharField(max_length=255, required=False)
    city = serializers.CharField(max_length=120, required=False)
    state = serializers.CharField(max_length=120, required=False)
    country = serializers.CharField(max_length=100, required=False)
    pin_code = serializers.CharField(max_length=20, required=False, allow_blank=True)
    latitude = serializers.DecimalField(
        max_digits=9, decimal_places=6, required=False, allow_null=True
    )
    longitude = serializers.DecimalField(
        max_digits=9, decimal_places=6, required=False, allow_null=True
    )
    nearby_landmark = serializers.CharField(max_length=255, required=False, allow_blank=True)
    website = serializers.URLField(max_length=300, required=False, allow_blank=True)
    business_phone = serializers.CharField(max_length=32, required=False, allow_blank=True)
    contact_email = serializers.EmailField(max_length=255, required=False, allow_blank=True)
    total_rooms = serializers.IntegerField(min_value=1, required=False)
    max_group_capacity = serializers.IntegerField(min_value=1, required=False)
    description = serializers.CharField(required=False, allow_blank=True)
    is_active = serializers.BooleanField(required=False)
