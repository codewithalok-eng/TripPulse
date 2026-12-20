from dataclasses import dataclass
from datetime import date

from apps.hotels.models import HotelProfile
from apps.route_intelligence.models import StopRole, TargetCityStopType
from apps.route_intelligence.services.city_matcher import (
    build_route_stops_for_package,
    distance_to_corridor_km,
    has_explicit_transit_phrasing,
    resolve_city_alias,
)
from apps.route_intelligence.services.date_matcher import evaluate_dates_for_hotel
from apps.route_intelligence.services.overnight_matcher import evaluate_overnight_for_hotel
from apps.travel_intelligence.models import TripPackage


@dataclass(frozen=True)
class HotelIntelligenceEvaluation:
    target_city: str
    target_city_in_route: bool
    target_city_stop_type: str
    route_evidence: str
    date_match_status: str
    estimated_arrival_date: date | None
    estimated_departure_date: date | None
    date_evidence: str
    overnight_classification: str
    overnight_evidence: str


def evaluate_trip_package_for_hotel(
    *,
    trip_package: TripPackage,
    hotel: HotelProfile,
) -> HotelIntelligenceEvaluation:
    """
    Evaluate a structured TripPackage against a specific HotelProfile's location,
    target dates, and overnight stay requirements with full evidence explanations.
    """
    hotel_city_resolved = resolve_city_alias(
        hotel.city,
        preferred_state=hotel.state,
        preferred_country=hotel.country,
    )
    target_canonical = hotel_city_resolved.canonical_city
    target_lower = target_canonical.lower()

    stops = build_route_stops_for_package(trip_package=trip_package)
    matching_stops = [
        s for s in stops if s.normalized_city.lower() == target_lower
    ]

    source_text = f"{trip_package.advertisement_version.title}\n{trip_package.advertisement_version.raw_content}"
    matching_nights = [
        n
        for n in trip_package.itinerary_nights.all()
        if resolve_city_alias(n.city_name).canonical_city.lower() == target_lower
    ]
    matching_days = [
        d
        for d in trip_package.itinerary_days.all()
        if resolve_city_alias(d.from_city).canonical_city.lower() == target_lower
        or resolve_city_alias(d.to_city).canonical_city.lower() == target_lower
    ]

    target_in_route = bool(matching_stops or matching_nights or matching_days)
    stop_type = TargetCityStopType.UNKNOWN
    route_evidence = ""

    if matching_stops or matching_nights or matching_days:
        roles = {s.stop_role for s in matching_stops}
        # If explicitly confirmed as an overnight/itinerary stop or origin/destination -> EXPLICIT_STOP
        if (
            matching_nights
            or matching_days
            or StopRole.ORIGIN in roles
            or StopRole.DESTINATION in roles
        ):
            stop_type = TargetCityStopType.EXPLICIT_STOP
            route_evidence = f"{target_canonical} appears as an explicit route/itinerary stop."
        elif StopRole.TRANSIT_THROUGH in roles or has_explicit_transit_phrasing(
            city_aliases=[target_canonical, hotel.city],
            source_text=source_text,
        ):
            stop_type = TargetCityStopType.EXPLICITLY_TRAVEL_THROUGH
            route_evidence = (
                f"Advertisement explicitly states the group will travel through {target_canonical}."
            )
        else:
            stop_type = TargetCityStopType.EXPLICIT_STOP
            route_evidence = f"{target_canonical} is listed as an explicit intermediate stop."
    else:
        # Check geographic corridor plausibility only when both origin & destination resolve
        origin_res = resolve_city_alias(trip_package.origin_city) if trip_package.origin_city else None
        dest_res = resolve_city_alias(trip_package.destination_city) if trip_package.destination_city else None
        target_lat = float(hotel.latitude) if hotel.latitude is not None else hotel_city_resolved.latitude
        target_lng = float(hotel.longitude) if hotel.longitude is not None else hotel_city_resolved.longitude

        if (
            origin_res
            and dest_res
            and origin_res.latitude is not None
            and origin_res.longitude is not None
            and dest_res.latitude is not None
            and dest_res.longitude is not None
            and target_lat is not None
            and target_lng is not None
        ):
            dist_km = distance_to_corridor_km(
                origin=(origin_res.latitude, origin_res.longitude),
                destination=(dest_res.latitude, dest_res.longitude),
                point=(target_lat, target_lng),
            )
            if dist_km <= 80.0:
                stop_type = TargetCityStopType.GEOGRAPHICALLY_POSSIBLE
                route_evidence = (
                    f"{target_canonical} is not named in the ad, but lies ~{dist_km} km from "
                    f"the {origin_res.canonical_city}->{dest_res.canonical_city} corridor (not confirmed)."
                )
            else:
                stop_type = TargetCityStopType.NOT_INCLUDED
                route_evidence = (
                    f"{target_canonical} is ~{dist_km} km away from the "
                    f"{origin_res.canonical_city}->{dest_res.canonical_city} route."
                )
        elif trip_package.origin_city or trip_package.destination_city:
            stop_type = TargetCityStopType.NOT_INCLUDED
            route_evidence = f"{target_canonical} is not mentioned in the advertised route."
        else:
            stop_type = TargetCityStopType.UNKNOWN
            route_evidence = "Insufficient route information in advertisement."

    date_res = evaluate_dates_for_hotel(trip_package=trip_package, hotel=hotel)
    overnight_res = evaluate_overnight_for_hotel(
        trip_package=trip_package,
        hotel=hotel,
        target_city_stop_type=stop_type,
    )

    return HotelIntelligenceEvaluation(
        target_city=target_canonical,
        target_city_in_route=target_in_route,
        target_city_stop_type=stop_type,
        route_evidence=route_evidence,
        date_match_status=date_res.date_match_status,
        estimated_arrival_date=date_res.estimated_arrival_date,
        estimated_departure_date=date_res.estimated_departure_date,
        date_evidence=date_res.date_evidence,
        overnight_classification=overnight_res.overnight_classification,
        overnight_evidence=overnight_res.overnight_evidence,
    )
