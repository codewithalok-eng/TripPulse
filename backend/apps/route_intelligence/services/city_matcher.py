import math
import re
from dataclasses import dataclass

from rapidfuzz import fuzz

from apps.route_intelligence.models import CityAlias, RouteStop, StopRole
from apps.travel_intelligence.models import TripPackage


@dataclass(frozen=True)
class ResolvedCity:
    raw_name: str
    canonical_city: str
    state: str
    country: str
    latitude: float | None
    longitude: float | None
    matched_via: str  # EXACT_ALIAS, FUZZY_ALIAS, UNRESOLVED


def _clean_city(name: str) -> str:
    return " ".join(name.strip().split())


def resolve_city_alias(
    raw_name: str,
    *,
    preferred_state: str = "",
    preferred_country: str = "India",
) -> ResolvedCity:
    """Resolve English, Hindi, historical, or fuzzy city names against CityAlias."""
    cleaned = _clean_city(raw_name)
    if not cleaned:
        return ResolvedCity(
            raw_name="",
            canonical_city="",
            state="",
            country="",
            latitude=None,
            longitude=None,
            matched_via="UNRESOLVED",
        )

    exact_matches = list(CityAlias.objects.filter(alias_name__iexact=cleaned))
    if not exact_matches:
        exact_matches = list(CityAlias.objects.filter(canonical_city__iexact=cleaned))

    if exact_matches:
        # Disambiguate homonyms by preferring matching state and country
        exact_matches.sort(
            key=lambda a: (
                a.country.lower() == preferred_country.lower(),
                bool(preferred_state) and a.state.lower() == preferred_state.lower(),
            ),
            reverse=True,
        )
        best = exact_matches[0]
        return ResolvedCity(
            raw_name=cleaned,
            canonical_city=best.canonical_city,
            state=best.state,
            country=best.country,
            latitude=float(best.latitude) if best.latitude is not None else None,
            longitude=float(best.longitude) if best.longitude is not None else None,
            matched_via="EXACT_ALIAS",
        )

    # RapidFuzz fallback for common spelling typos (e.g., Luckhnow -> Lucknow)
    best_alias: CityAlias | None = None
    best_score = 0.0
    for candidate in CityAlias.objects.all():
        score = fuzz.ratio(cleaned.lower(), candidate.alias_name.lower())
        if score > best_score:
            best_score = score
            best_alias = candidate

    if best_alias is not None and best_score >= 86.0:
        return ResolvedCity(
            raw_name=cleaned,
            canonical_city=best_alias.canonical_city,
            state=best_alias.state,
            country=best_alias.country,
            latitude=float(best_alias.latitude) if best_alias.latitude is not None else None,
            longitude=float(best_alias.longitude) if best_alias.longitude is not None else None,
            matched_via="FUZZY_ALIAS",
        )

    return ResolvedCity(
        raw_name=cleaned,
        canonical_city=cleaned,
        state="",
        country="",
        latitude=None,
        longitude=None,
        matched_via="UNRESOLVED",
    )


def has_explicit_transit_phrasing(*, city_aliases: list[str], source_text: str) -> bool:
    """Detect phrases like 'travel through Lucknow', 'passing through Lucknow', or 'en route via Lucknow'."""
    lower_text = source_text.lower()
    for alias in city_aliases:
        escaped = re.escape(alias.lower())
        pattern = rf"\b(?:travel(?:ling|ing)?\s+through|pass(?:ing)?\s+through|en\s*route\s+(?:via|through)|transit\s+(?:via|through))\s+{escaped}\b"
        if re.search(pattern, lower_text):
            return True
    return False


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def distance_to_corridor_km(
    *,
    origin: tuple[float, float],
    destination: tuple[float, float],
    point: tuple[float, float],
) -> float:
    """Approximate minimum distance (km) from a point to the great-circle/planar segment."""
    # Equirectangular projection around corridor midpoint (accurate across regional Indian corridors)
    lat_avg = math.radians((origin[0] + destination[0] + point[0]) / 3.0)
    kx = 111.32 * math.cos(lat_avg)
    ky = 110.574

    ax, ay = origin[1] * kx, origin[0] * ky
    bx, by = destination[1] * kx, destination[0] * ky
    px, py = point[1] * kx, point[0] * ky

    abx, aby = bx - ax, by - ay
    ab_len_sq = abx * abx + aby * aby
    if ab_len_sq == 0:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * abx + (py - ay) * aby) / ab_len_sq))
    proj_x, proj_y = ax + t * abx, ay + t * aby
    return round(math.hypot(px - proj_x, py - proj_y), 1)


def build_route_stops_for_package(*, trip_package: TripPackage) -> list[RouteStop]:
    """Normalize TripPackage.advertised_route into persisted RouteStop records."""
    existing = list(trip_package.route_stops.order_by("sequence_order"))
    if existing:
        return existing

    route_names = list(trip_package.advertised_route or [])
    if not route_names:
        if trip_package.origin_city:
            route_names.append(trip_package.origin_city)
        if trip_package.destination_city and trip_package.destination_city not in route_names:
            route_names.append(trip_package.destination_city)

    if not route_names:
        return []

    source_text = trip_package.advertisement_version.raw_content
    stops: list[RouteStop] = []
    total = len(route_names)
    for idx, raw_city in enumerate(route_names, start=1):
        resolved = resolve_city_alias(raw_city)
        aliases = [raw_city, resolved.canonical_city]
        if idx == 1:
            role = StopRole.ORIGIN
        elif idx == total:
            role = StopRole.DESTINATION
        elif has_explicit_transit_phrasing(city_aliases=aliases, source_text=source_text):
            role = StopRole.TRANSIT_THROUGH
        else:
            role = StopRole.INTERMEDIATE

        stops.append(
            RouteStop(
                trip_package=trip_package,
                sequence_order=idx,
                raw_city_name=raw_city[:150],
                normalized_city=resolved.canonical_city[:120],
                state=resolved.state[:120],
                country=(resolved.country or "India")[:100],
                stop_role=role,
            )
        )

    RouteStop.objects.bulk_create(stops)
    return list(trip_package.route_stops.order_by("sequence_order"))
