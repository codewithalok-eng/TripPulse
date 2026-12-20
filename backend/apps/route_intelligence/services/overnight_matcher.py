import re
from dataclasses import dataclass

from apps.hotels.models import HotelProfile
from apps.route_intelligence.models import TargetCityStopType
from apps.route_intelligence.services.city_matcher import resolve_city_alias
from apps.travel_intelligence.models import AccommodationStatus, TripPackage


@dataclass(frozen=True)
class OvernightIntelligenceResult:
    overnight_classification: str
    overnight_evidence: str


def evaluate_overnight_for_hotel(
    *,
    trip_package: TripPackage,
    hotel: HotelProfile,
    target_city_stop_type: str,
) -> OvernightIntelligenceResult:
    """
    Determine accommodation opportunity in the hotel's city using explicit itinerary nights
    and textual evidence. Never infers confirmed overnight stays from geography alone.
    """
    hotel_city_resolved = resolve_city_alias(
        hotel.city,
        preferred_state=hotel.state,
        preferred_country=hotel.country,
    )
    target_canonical = hotel_city_resolved.canonical_city.lower()

    # 1. Explicit ItineraryNight records for the hotel city
    matching_nights = [
        n
        for n in trip_package.itinerary_nights.order_by("night_number")
        if resolve_city_alias(n.city_name).canonical_city.lower() == target_canonical
    ]
    if matching_nights:
        confirmed = [
            n for n in matching_nights if n.accommodation_status == AccommodationStatus.CONFIRMED_OVERNIGHT
        ]
        if confirmed:
            return OvernightIntelligenceResult(
                overnight_classification=AccommodationStatus.CONFIRMED_OVERNIGHT,
                overnight_evidence=(
                    f"{len(confirmed)} confirmed overnight stay(s) in {hotel.city}: "
                    f"{confirmed[0].evidence_text}"
                ).strip(),
            )
        possible = [
            n for n in matching_nights if n.accommodation_status == AccommodationStatus.POSSIBLE_OVERNIGHT
        ]
        if possible:
            return OvernightIntelligenceResult(
                overnight_classification=AccommodationStatus.POSSIBLE_OVERNIGHT,
                overnight_evidence=(
                    f"Possible overnight stay in {hotel.city}: {possible[0].evidence_text}"
                ).strip(),
            )
        no_overnight = [
            n for n in matching_nights if n.accommodation_status == AccommodationStatus.NO_OVERNIGHT
        ]
        if no_overnight:
            return OvernightIntelligenceResult(
                overnight_classification=AccommodationStatus.NO_OVERNIGHT,
                overnight_evidence=(
                    f"Explicitly no overnight stay in {hotel.city}: {no_overnight[0].evidence_text}"
                ).strip(),
            )

    source_text = f"{trip_package.advertisement_version.title}\n{trip_package.advertisement_version.raw_content}"
    lower_text = source_text.lower()
    city_escaped = re.escape(target_canonical)

    # 2. Explicit same-day / no-night-halt exclusion
    no_stay_patterns = [
        rf"\bno\s+(?:night\s+halt|overnight\s+stay|hotel\s+stay)\s+(?:in|at)\s+{city_escaped}\b",
        rf"\bsame\s+day\s+(?:return|transit|trip)\b.*\b{city_escaped}\b",
        rf"\b{city_escaped}\b.*\bsame\s+day\s+(?:return|departure|exit)\b",
    ]
    for pat in no_stay_patterns:
        if re.search(pat, lower_text):
            return OvernightIntelligenceResult(
                overnight_classification=AccommodationStatus.NO_OVERNIGHT,
                overnight_evidence=f"Advertisement indicates same-day transit / no night halt in {hotel.city}.",
            )

    # 3. Explicit overnight / hotel / night-halt phrasing in raw text
    stay_patterns = [
        rf"\b(?:night\s+halt|overnight(?:\s+stay)?|hotel\s+stay|nights?\s+(?:stay|in))\s+(?:in|at)\s+{city_escaped}\b",
        rf"\b\d+\s+nights?\b[^.\n]{{0,40}}\b{city_escaped}\b",
    ]
    for pat in stay_patterns:
        match = re.search(pat, lower_text)
        if match:
            return OvernightIntelligenceResult(
                overnight_classification=AccommodationStatus.CONFIRMED_OVERNIGHT,
                overnight_evidence=f"Advertisement explicitly mentions overnight stay: '{match.group(0)}'.",
            )

    # 4. Critical business rules:
    # - EXPLICITLY_TRAVEL_THROUGH or GEOGRAPHICALLY_POSSIBLE without stay evidence -> UNKNOWN
    # - EXPLICIT_STOP on multi-day itinerary without explicit night confirmation -> POSSIBLE_OVERNIGHT
    if target_city_stop_type == TargetCityStopType.EXPLICIT_STOP:
        is_multi_day = (
            (trip_package.duration_nights is not None and trip_package.duration_nights >= 1)
            or (trip_package.duration_days is not None and trip_package.duration_days >= 2)
            or len(trip_package.advertised_route or []) >= 2
        )
        if is_multi_day:
            return OvernightIntelligenceResult(
                overnight_classification=AccommodationStatus.POSSIBLE_OVERNIGHT,
                overnight_evidence=(
                    f"{hotel.city} is an explicit stop on a multi-day itinerary, "
                    "but no confirmed hotel/night-halt wording was stated."
                ),
            )

    if target_city_stop_type == TargetCityStopType.NOT_INCLUDED:
        return OvernightIntelligenceResult(
            overnight_classification=AccommodationStatus.NO_OVERNIGHT,
            overnight_evidence=f"{hotel.city} is not included in the advertised route.",
        )

    return OvernightIntelligenceResult(
        overnight_classification=AccommodationStatus.UNKNOWN,
        overnight_evidence=(
            f"Advertisement does not establish overnight accommodation requirements in {hotel.city}."
        ),
    )
