from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import F, Q

from apps.core.models import TenantScopedModel


class HotelCategory(models.TextChoices):
    LUXURY = "LUXURY", "Luxury"
    BOUTIQUE = "BOUTIQUE", "Boutique"
    BUSINESS = "BUSINESS", "Business"
    RESORT = "RESORT", "Resort"
    HERITAGE = "HERITAGE", "Heritage"
    BUDGET = "BUDGET", "Budget"
    OTHER = "OTHER", "Other"


class KeywordCategory(models.TextChoices):
    CITY = "CITY", "City"
    CORRIDOR = "CORRIDOR", "Travel Corridor"
    TOUR_PACKAGE = "TOUR_PACKAGE", "Tour Package"
    LANDMARK = "LANDMARK", "Landmark"
    GROUP_TYPE = "GROUP_TYPE", "Group Type"
    CUSTOM = "CUSTOM", "Custom"


class HotelProfile(TenantScopedModel):
    """Subscribed hotel property belonging to a tenant organization."""

    name = models.CharField(max_length=200)
    category = models.CharField(
        max_length=30,
        choices=HotelCategory.choices,
        default=HotelCategory.BUSINESS,
    )
    address_line = models.CharField(max_length=255)
    city = models.CharField(max_length=120, db_index=True)
    state = models.CharField(max_length=120, db_index=True)
    country = models.CharField(max_length=100, default="India")
    pin_code = models.CharField(max_length=20, blank=True)
    latitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        null=True,
        blank=True,
        validators=[MinValueValidator(-90), MaxValueValidator(90)],
    )
    longitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        null=True,
        blank=True,
        validators=[MinValueValidator(-180), MaxValueValidator(180)],
    )
    location_verified = models.BooleanField(default=False)
    nearby_landmark = models.CharField(max_length=255, blank=True)
    website = models.URLField(max_length=300, blank=True)
    business_phone = models.CharField(max_length=32, blank=True)
    contact_email = models.EmailField(max_length=255, blank=True)
    total_rooms = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    max_group_capacity = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        db_table = "hotels_hotel_profile"
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "name", "city"],
                name="uq_hotel_org_name_city",
            ),
            models.CheckConstraint(
                condition=Q(total_rooms__gte=1),
                name="chk_hotel_total_rooms_gte_1",
            ),
            models.CheckConstraint(
                condition=Q(max_group_capacity__gte=1),
                name="chk_hotel_max_group_capacity_gte_1",
            ),
            models.CheckConstraint(
                condition=(
                    Q(latitude__isnull=True, longitude__isnull=True)
                    | (
                        Q(latitude__gte=-90, latitude__lte=90)
                        & Q(longitude__gte=-180, longitude__lte=180)
                    )
                ),
                name="chk_hotel_lat_lng_pair",
            ),
        ]
        indexes = [
            models.Index(fields=["organization", "is_active", "city"]),
            models.Index(fields=["city", "state", "country"]),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.city})"


class HotelRoomCategory(TenantScopedModel):
    """Room inventory breakdown for a subscribed hotel."""

    hotel = models.ForeignKey(
        HotelProfile,
        on_delete=models.CASCADE,
        related_name="room_categories",
    )
    name = models.CharField(max_length=120)
    room_count = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    max_occupancy_per_room = models.PositiveIntegerField(
        default=2,
        validators=[MinValueValidator(1)],
    )
    base_tariff_inr = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
    )

    class Meta:
        db_table = "hotels_room_category"
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["hotel", "name"],
                name="uq_room_category_hotel_name",
            ),
            models.CheckConstraint(
                condition=Q(room_count__gte=1) & Q(max_occupancy_per_room__gte=1),
                name="chk_room_category_positive_counts",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.hotel.name} - {self.name}"


class HotelKeyword(TenantScopedModel):
    """Target discovery keyword configured per hotel."""

    hotel = models.ForeignKey(
        HotelProfile,
        on_delete=models.CASCADE,
        related_name="keywords",
    )
    keyword = models.CharField(max_length=150)
    category = models.CharField(
        max_length=30,
        choices=KeywordCategory.choices,
        default=KeywordCategory.CUSTOM,
    )
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        db_table = "hotels_keyword"
        ordering = ["keyword"]
        constraints = [
            models.UniqueConstraint(
                fields=["hotel", "keyword"],
                name="uq_hotel_keyword_hotel_kw",
            ),
        ]
        indexes = [
            models.Index(fields=["hotel", "is_active"]),
        ]

    def __str__(self) -> str:
        return f"{self.hotel.name}: {self.keyword}"


class HotelSearchConfiguration(TenantScopedModel):
    """Hotel-specific lead discovery dates, group size bounds, and schedule."""

    hotel = models.OneToOneField(
        HotelProfile,
        on_delete=models.CASCADE,
        related_name="search_configuration",
    )
    target_start_date = models.DateField()
    target_end_date = models.DateField()
    min_group_size = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])
    max_group_size = models.PositiveIntegerField(default=50, validators=[MinValueValidator(1)])
    nearby_cities = models.JSONField(default=list)
    travel_categories = models.JSONField(default=list)
    preferred_sources = models.JSONField(default=list)
    schedule_cron = models.CharField(max_length=100, default="0 6 * * *")
    is_auto_search_enabled = models.BooleanField(default=True)

    class Meta:
        db_table = "hotels_search_configuration"
        constraints = [
            models.CheckConstraint(
                condition=Q(target_end_date__gte=F("target_start_date")),
                name="chk_search_cfg_end_gte_start",
            ),
            models.CheckConstraint(
                condition=Q(min_group_size__gte=1) & Q(max_group_size__gte=F("min_group_size")),
                name="chk_search_cfg_group_size_range",
            ),
        ]

    def __str__(self) -> str:
        return f"SearchConfig({self.hotel.name}: {self.target_start_date}..{self.target_end_date})"
