from dataclasses import dataclass
from datetime import date, timedelta

from apps.hotels.models import HotelProfile
from apps.route_intelligence.models import DateMatchStatus
from apps.route_intelligence.services.city_matcher import resolve_city_alias
from apps.travel_intelligence.models import TripPackage


@dataclass(frozen=True)
class DateIntelligenceResult:
    date_match_status: str
    estimated_arrival_date: date | None
    estimated_departure_date: date | None
    date_evidence: str


def evaluate_dates_for_hotel(
    *,
    trip_package: TripPackage,
    hotel: HotelProfile,
) -> DateIntelligenceResult:
    """
    Compare package dates against hotel target dates.
    Never treats incomplete dates as confirmed matches or fabricates arrival dates.
    """
    config = getattr(hotel, "search_configuration", None)
    hotel_city_resolved = resolve_city_alias(
        hotel.city,
        preferred_state=hotel.state,
        preferred_country=hotel.country,
    )
    target_canonical = hotel_city_resolved.canonical_city.lower()

    # Determine evidence-backed city arrival/departure dates if explicitly supported
    est_arrival: date | None = None
    est_departure: date | None = None

    days = list(trip_package.itinerary_days.order_by("day_number"))
    matching_days = [
        d
        for d in days
        if resolve_city_alias(d.from_city).canonical_city.lower() == target_canonical
        or resolve_city_alias(d.to_city).canonical_city.lower() == target_canonical
    ]
    if matching_days:
        first_day = matching_days[0]
        last_day = matching_days[-1]
        if first_day.calendar_date is not None:
            est_arrival = first_day.calendar_date
        elif trip_package.departure_date is not None:
            est_arrival = trip_package.departure_date + timedelta(days=first_day.day_number - 1)

        if last_day.calendar_date is not None:
            est_departure = last_day.calendar_date
        elif trip_package.departure_date is not None:
            est_departure = trip_package.departure_date + timedelta(days=last_day.day_number - 1)
    elif (
        trip_package.origin_city
        and trip_package.departure_date is not None
        and resolve_city_alias(trip_package.origin_city).canonical_city.lower() == target_canonical
    ):
        est_arrival = trip_package.departure_date

    dep = trip_package.departure_date
    ret = trip_package.return_date
    if ret is None and dep is not None and trip_package.duration_days is not None:
        ret = dep + timedelta(days=max(0, trip_package.duration_days - 1))

    if config is None:
        return DateIntelligenceResult(
            date_match_status=DateMatchStatus.UNKNOWN,
            estimated_arrival_date=est_arrival,
            estimated_departure_date=est_departure,
            date_evidence="Hotel has no target search date configuration.",
        )

    t_start = config.target_start_date
    t_end = config.target_end_date

    if dep is None and ret is None:
        return DateIntelligenceResult(
            date_match_status=DateMatchStatus.UNKNOWN,
            estimated_arrival_date=est_arrival,
            estimated_departure_date=est_departure,
            date_evidence="Advertisement does not state travel dates.",
        )

    # Full trip window available (departure + return or duration)
    if dep is not None and ret is not None:
        if est_arrival is not None and t_start <= est_arrival <= t_end:
            return DateIntelligenceResult(
                date_match_status=DateMatchStatus.EXACT_MATCH,
                estimated_arrival_date=est_arrival,
                estimated_departure_date=est_departure,
                date_evidence=(
                    f"Evidence-backed city arrival {est_arrival} falls inside "
                    f"hotel target window {t_start}..{t_end}."
                ),
            )
        if dep <= t_end and ret >= t_start:
            if t_start <= dep <= t_end and t_start <= ret <= t_end:
                return DateIntelligenceResult(
                    date_match_status=DateMatchStatus.EXACT_MATCH,
                    estimated_arrival_date=est_arrival,
                    estimated_departure_date=est_departure,
                    date_evidence=f"Trip dates {dep}..{ret} fall inside target window {t_start}..{t_end}.",
                )
            return DateIntelligenceResult(
                date_match_status=DateMatchStatus.RANGE_OVERLAP,
                estimated_arrival_date=est_arrival,
                estimated_departure_date=est_departure,
                date_evidence=f"Trip dates {dep}..{ret} overlap target window {t_start}..{t_end}.",
            )
        return DateIntelligenceResult(
            date_match_status=DateMatchStatus.NO_OVERLAP,
            estimated_arrival_date=est_arrival,
            estimated_departure_date=est_departure,
            date_evidence=f"Trip dates {dep}..{ret} do not overlap target window {t_start}..{t_end}.",
        )

    # Only departure_date known (no return date / duration): treat as PARTIAL_DATE, never full confirmed match
    known_date = dep or ret
    assert known_date is not None
    if t_start <= known_date <= t_end:
        return DateIntelligenceResult(
            date_match_status=DateMatchStatus.PARTIAL_DATE,
            estimated_arrival_date=est_arrival,
            estimated_departure_date=est_departure,
            date_evidence=(
                f"Departure date {known_date} falls inside target window {t_start}..{t_end}, "
                "but full return date/duration is missing (partial date match)."
            ),
        )
    if known_date > t_end:
        return DateIntelligenceResult(
            date_match_status=DateMatchStatus.NO_OVERLAP,
            estimated_arrival_date=est_arrival,
            estimated_departure_date=est_departure,
            date_evidence=f"Departure date {known_date} is after hotel target window {t_start}..{t_end}.",
        )
    # Departure is slightly before t_start without return date -> cannot confirm or rule out overlap
    return DateIntelligenceResult(
        date_match_status=DateMatchStatus.PARTIAL_DATE,
        estimated_arrival_date=est_arrival,
        estimated_departure_date=est_departure,
        date_evidence=(
            f"Departure date {known_date} precedes target window {t_start}..{t_end} "
            "with unknown return date."
        ),
    )
