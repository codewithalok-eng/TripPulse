import re
from datetime import date
from decimal import Decimal
from typing import Any
from uuid import UUID

import phonenumbers
from django.db import IntegrityError, transaction
from rest_framework.exceptions import NotFound, ValidationError

from apps.hotels.models import (
    HotelKeyword,
    HotelProfile,
    HotelRoomCategory,
    HotelSearchConfiguration,
    KeywordCategory,
)
from apps.hotels.selectors import get_hotel_for_organization
from apps.organizations.models import Organization
from apps.subscriptions.services import check_hotel_creation_limit
from integrations.geocoding import (
    BaseGeocodingProvider,
    GeocodingResult,
    get_geocoding_provider,
)

CRON_PATTERN = re.compile(r"^(\S+\s+){4}\S+$")


def _normalize_phone(raw_phone: str, default_region: str = "IN") -> str:
    cleaned = raw_phone.strip()
    if not cleaned:
        return ""
    try:
        parsed = phonenumbers.parse(cleaned, default_region)
    except phonenumbers.NumberParseException as exc:
        raise ValidationError({"business_phone": ["Invalid phone number format."]}) from exc
    if not phonenumbers.is_valid_number(parsed):
        raise ValidationError({"business_phone": ["Phone number is not valid."]})
    return phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)


def _validate_coordinates_pair(
    latitude: Decimal | None,
    longitude: Decimal | None,
) -> None:
    if (latitude is None) != (longitude is None):
        raise ValidationError(
            {"coordinates": ["Both latitude and longitude must be provided together."]}
        )
    if latitude is not None and (latitude < Decimal("-90") or latitude > Decimal("90")):
        raise ValidationError({"latitude": ["Latitude must be between -90 and 90."]})
    if longitude is not None and (longitude < Decimal("-180") or longitude > Decimal("180")):
        raise ValidationError({"longitude": ["Longitude must be between -180 and 180."]})


def _validate_cron_expression(cron_expr: str) -> str:
    expr = " ".join(cron_expr.strip().split())
    if not CRON_PATTERN.match(expr):
        raise ValidationError(
            {"schedule_cron": ["Cron expression must contain exactly 5 space-separated fields."]}
        )
    return expr


def geocode_hotel_address(
    *,
    address_query: str,
    provider: BaseGeocodingProvider | None = None,
) -> GeocodingResult | None:
    """Resolve an address query via an authorized geocoding provider without fabrication."""
    geocoder = provider or get_geocoding_provider()
    return geocoder.geocode_address(address_query)


@transaction.atomic
def create_hotel(
    *,
    organization: Organization,
    name: str,
    category: str,
    address_line: str,
    city: str,
    state: str,
    country: str = "India",
    pin_code: str = "",
    latitude: Decimal | None = None,
    longitude: Decimal | None = None,
    nearby_landmark: str = "",
    website: str = "",
    business_phone: str = "",
    contact_email: str = "",
    total_rooms: int,
    max_group_capacity: int,
    description: str = "",
    auto_geocode: bool = False,
    geocoding_provider: BaseGeocodingProvider | None = None,
) -> HotelProfile:
    """Register a new hotel profile under the tenant organization."""
    _validate_coordinates_pair(latitude, longitude)
    normalized_phone = _normalize_phone(business_phone)
    check_hotel_creation_limit(organization=organization)

    location_verified = latitude is not None and longitude is not None
    resolved_lat = latitude
    resolved_lng = longitude
    resolved_pin = pin_code.strip()

    if not location_verified and auto_geocode:
        query_parts = [address_line, nearby_landmark, city, state, country, pin_code]
        query = ", ".join(p.strip() for p in query_parts if p and p.strip())
        geo_result = geocode_hotel_address(address_query=query, provider=geocoding_provider)
        if geo_result is not None:
            resolved_lat = geo_result.latitude
            resolved_lng = geo_result.longitude
            resolved_pin = resolved_pin or geo_result.pin_code
            location_verified = True

    try:
        hotel = HotelProfile.objects.create(
            organization=organization,
            name=name.strip(),
            category=category,
            address_line=address_line.strip(),
            city=city.strip(),
            state=state.strip(),
            country=country.strip() or "India",
            pin_code=resolved_pin,
            latitude=resolved_lat,
            longitude=resolved_lng,
            location_verified=location_verified,
            nearby_landmark=nearby_landmark.strip(),
            website=website.strip(),
            business_phone=normalized_phone,
            contact_email=contact_email.strip().lower(),
            total_rooms=total_rooms,
            max_group_capacity=max_group_capacity,
            description=description.strip(),
            is_active=True,
        )
    except IntegrityError as exc:
        raise ValidationError(
            {"name": ["A hotel with this name and city already exists in your organization."]}
        ) from exc

    return hotel


@transaction.atomic
def update_hotel(
    *,
    organization: Organization,
    hotel_id: UUID,
    **fields: Any,
) -> HotelProfile:
    """Update an existing hotel profile belonging to the organization."""
    hotel = get_hotel_for_organization(organization=organization, hotel_id=hotel_id)

    lat = fields.get("latitude", hotel.latitude)
    lng = fields.get("longitude", hotel.longitude)
    _validate_coordinates_pair(lat, lng)

    if "business_phone" in fields and fields["business_phone"] is not None:
        fields["business_phone"] = _normalize_phone(fields["business_phone"])

    updatable = {
        "name",
        "category",
        "address_line",
        "city",
        "state",
        "country",
        "pin_code",
        "latitude",
        "longitude",
        "nearby_landmark",
        "website",
        "business_phone",
        "contact_email",
        "total_rooms",
        "max_group_capacity",
        "description",
        "is_active",
    }
    changed: list[str] = []
    for key, value in fields.items():
        if key in updatable and value is not None:
            cleaned = value.strip() if isinstance(value, str) else value
            if key == "contact_email" and isinstance(cleaned, str):
                cleaned = cleaned.lower()
            setattr(hotel, key, cleaned)
            changed.append(key)

    if "latitude" in fields or "longitude" in fields:
        hotel.location_verified = hotel.latitude is not None and hotel.longitude is not None
        changed.append("location_verified")

    if changed:
        changed.append("updated_at")
        try:
            hotel.save(update_fields=changed)
        except IntegrityError as exc:
            raise ValidationError(
                {"name": ["A hotel with this name and city already exists in your organization."]}
            ) from exc
    return hotel


@transaction.atomic
def deactivate_hotel(*, organization: Organization, hotel_id: UUID) -> HotelProfile:
    """Soft-deactivate a hotel while preserving lead and CRM history."""
    hotel = get_hotel_for_organization(organization=organization, hotel_id=hotel_id)
    if hotel.is_active:
        hotel.is_active = False
        hotel.save(update_fields=["is_active", "updated_at"])
    return hotel


@transaction.atomic
def upsert_search_configuration(
    *,
    organization: Organization,
    hotel_id: UUID,
    target_start_date: date,
    target_end_date: date,
    min_group_size: int = 1,
    max_group_size: int = 50,
    nearby_cities: list[str] | None = None,
    travel_categories: list[str] | None = None,
    preferred_sources: list[str] | None = None,
    schedule_cron: str = "0 6 * * *",
    is_auto_search_enabled: bool = True,
) -> HotelSearchConfiguration:
    """Create or update a hotel's target dates, capacity rules, and search schedule."""
    hotel = get_hotel_for_organization(organization=organization, hotel_id=hotel_id)

    if target_end_date < target_start_date:
        raise ValidationError(
            {"target_end_date": ["Target end date must be on or after target start date."]}
        )
    if min_group_size < 1 or max_group_size < min_group_size:
        raise ValidationError(
            {"max_group_size": ["Maximum group size must be >= minimum group size (>= 1)."]}
        )

    validated_cron = _validate_cron_expression(schedule_cron)
    cleaned_cities = [c.strip() for c in (nearby_cities or []) if c and c.strip()]
    cleaned_categories = [c.strip() for c in (travel_categories or []) if c and c.strip()]
    cleaned_sources = [s.strip() for s in (preferred_sources or []) if s and s.strip()]

    config, _ = HotelSearchConfiguration.objects.update_or_create(
        hotel=hotel,
        defaults={
            "organization": organization,
            "target_start_date": target_start_date,
            "target_end_date": target_end_date,
            "min_group_size": min_group_size,
            "max_group_size": max_group_size,
            "nearby_cities": cleaned_cities,
            "travel_categories": cleaned_categories,
            "preferred_sources": cleaned_sources,
            "schedule_cron": validated_cron,
            "is_auto_search_enabled": is_auto_search_enabled,
        },
    )
    return config


@transaction.atomic
def add_hotel_keyword(
    *,
    organization: Organization,
    hotel_id: UUID,
    keyword: str,
    category: str = KeywordCategory.CUSTOM,
    is_active: bool = True,
) -> HotelKeyword:
    """Add a normalized discovery keyword to a hotel."""
    hotel = get_hotel_for_organization(organization=organization, hotel_id=hotel_id)
    cleaned = " ".join(keyword.strip().split())
    if not cleaned:
        raise ValidationError({"keyword": ["Keyword cannot be empty."]})

    if HotelKeyword.objects.filter(hotel=hotel, keyword__iexact=cleaned).exists():
        raise ValidationError({"keyword": ["This keyword already exists for the hotel."]})

    return HotelKeyword.objects.create(
        organization=organization,
        hotel=hotel,
        keyword=cleaned,
        category=category,
        is_active=is_active,
    )


@transaction.atomic
def remove_hotel_keyword(
    *,
    organization: Organization,
    hotel_id: UUID,
    keyword_id: UUID,
) -> None:
    hotel = get_hotel_for_organization(organization=organization, hotel_id=hotel_id)
    kw = HotelKeyword.objects.for_organization(organization.id).filter(
        hotel=hotel, id=keyword_id
    ).first()
    if kw is None:
        raise NotFound("Keyword not found for this hotel.")
    kw.delete()


@transaction.atomic
def add_room_category(
    *,
    organization: Organization,
    hotel_id: UUID,
    name: str,
    room_count: int,
    max_occupancy_per_room: int = 2,
    base_tariff_inr: Decimal | None = None,
) -> HotelRoomCategory:
    hotel = get_hotel_for_organization(organization=organization, hotel_id=hotel_id)
    cleaned_name = name.strip()
    if HotelRoomCategory.objects.filter(hotel=hotel, name__iexact=cleaned_name).exists():
        raise ValidationError({"name": ["Room category with this name already exists."]})

    return HotelRoomCategory.objects.create(
        organization=organization,
        hotel=hotel,
        name=cleaned_name,
        room_count=room_count,
        max_occupancy_per_room=max_occupancy_per_room,
        base_tariff_inr=base_tariff_inr,
    )


@transaction.atomic
def update_room_category(
    *,
    organization: Organization,
    hotel_id: UUID,
    category_id: UUID,
    **fields: Any,
) -> HotelRoomCategory:
    hotel = get_hotel_for_organization(organization=organization, hotel_id=hotel_id)
    room_cat = (
        HotelRoomCategory.objects.for_organization(organization.id)
        .filter(hotel=hotel, id=category_id)
        .first()
    )
    if room_cat is None:
        raise NotFound("Room category not found for this hotel.")

    changed: list[str] = []
    for key in ("name", "room_count", "max_occupancy_per_room", "base_tariff_inr"):
        if key in fields and fields[key] is not None:
            val = fields[key].strip() if isinstance(fields[key], str) else fields[key]
            setattr(room_cat, key, val)
            changed.append(key)
    if changed:
        changed.append("updated_at")
        room_cat.save(update_fields=changed)
    return room_cat


@transaction.atomic
def delete_room_category(
    *,
    organization: Organization,
    hotel_id: UUID,
    category_id: UUID,
) -> None:
    hotel = get_hotel_for_organization(organization=organization, hotel_id=hotel_id)
    room_cat = (
        HotelRoomCategory.objects.for_organization(organization.id)
        .filter(hotel=hotel, id=category_id)
        .first()
    )
    if room_cat is None:
        raise NotFound("Room category not found for this hotel.")
    room_cat.delete()
