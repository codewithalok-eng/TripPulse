from dataclasses import dataclass
from datetime import date

from apps.hotels.models import HotelKeyword, HotelProfile, HotelSearchConfiguration


@dataclass(frozen=True)
class GeneratedQuery:
    text: str
    strategy: str


def _month_year_labels(start_date: date, end_date: date) -> list[str]:
    """Extract unique 'Month YYYY' labels covered by the hotel target date range."""
    labels: list[str] = []
    seen: set[str] = set()
    cursor_year = start_date.year
    cursor_month = start_date.month
    while (cursor_year, cursor_month) <= (end_date.year, end_date.month):
        label = date(cursor_year, cursor_month, 1).strftime("%B %Y")
        if label not in seen:
            seen.add(label)
            labels.append(label)
        if cursor_month == 12:
            cursor_year += 1
            cursor_month = 1
        else:
            cursor_month += 1
    return labels


def generate_queries_for_hotel(
    *,
    hotel: HotelProfile,
    config: HotelSearchConfiguration | None = None,
    keywords: list[HotelKeyword] | None = None,
    max_queries: int = 12,
) -> list[GeneratedQuery]:
    """
    Generate high-intent, deduplicated travel advertisement search queries
    from hotel location, target dates, nearby hubs, group size, and keywords.
    """
    city = hotel.city.strip()
    state = hotel.state.strip()

    month_labels = (
        _month_year_labels(config.target_start_date, config.target_end_date)
        if config is not None
        else []
    )
    primary_month = month_labels[0] if month_labels else ""
    is_group_focused = config is None or config.max_group_size >= 5
    group_prefix = "group tour" if is_group_focused else "tour package"

    candidates: list[GeneratedQuery] = []

    # 1. Core target city + group/date intent
    if primary_month:
        candidates.append(
            GeneratedQuery(
                text=f"{city} {group_prefix} package {primary_month}",
                strategy="CITY_GROUP_DATE",
            )
        )
    else:
        candidates.append(
            GeneratedQuery(
                text=f"{city} {group_prefix} package",
                strategy="CITY_GROUP",
            )
        )

    # 2. Travel corridors via hotel city using nearby cities (e.g. Ayodhya/Varanasi via Lucknow)
    nearby = [c.strip() for c in (config.nearby_cities if config else []) if c and c.strip()]
    if nearby:
        hub_a = nearby[0]
        via_date = f" {primary_month}" if primary_month else ""
        candidates.append(
            GeneratedQuery(
                text=f"{hub_a} tour via {city}{via_date}",
                strategy="CORRIDOR_VIA_CITY",
            )
        )
        if len(nearby) >= 2:
            hub_b = nearby[1]
            candidates.append(
                GeneratedQuery(
                    text=f"{city} {hub_a} {hub_b} {group_prefix}{via_date}",
                    strategy="MULTI_CITY_CIRCUIT",
                )
            )
            candidates.append(
                GeneratedQuery(
                    text=f"Delhi to {hub_b} tour via {city}{via_date}",
                    strategy="TRANSIT_CORRIDOR",
                )
            )

    # 3. Travel categories combined with hotel city/state
    categories = [c.strip() for c in (config.travel_categories if config else []) if c and c.strip()]
    for category in categories[:2]:
        suffix = f" {primary_month}" if primary_month else ""
        candidates.append(
            GeneratedQuery(
                text=f"{category} {city} {state}{suffix}",
                strategy="CATEGORY_LOCATION",
            )
        )

    # 4. Hotel-configured keywords enriched with month/year when helpful
    active_keywords = keywords if keywords is not None else list(hotel.keywords.filter(is_active=True))
    for kw in active_keywords:
        kw_text = kw.keyword.strip()
        if not kw_text:
            continue
        if primary_month and primary_month.lower() not in kw_text.lower():
            candidates.append(
                GeneratedQuery(
                    text=f"{kw_text} {primary_month}",
                    strategy="KEYWORD_DATE",
                )
            )
        else:
            candidates.append(
                GeneratedQuery(
                    text=kw_text,
                    strategy="KEYWORD_EXACT",
                )
            )

    # 5. Nearby landmark fallback if configured
    if hotel.nearby_landmark.strip():
        candidates.append(
            GeneratedQuery(
                text=f"{city} {hotel.nearby_landmark.strip()} tour group",
                strategy="LANDMARK_INTENT",
            )
        )

    # Deduplicate case-insensitively while preserving strategy priority order
    deduped: list[GeneratedQuery] = []
    seen_texts: set[str] = set()
    for item in candidates:
        normalized = " ".join(item.text.split())
        key = normalized.lower()
        if key not in seen_texts:
            seen_texts.add(key)
            deduped.append(GeneratedQuery(text=normalized, strategy=item.strategy))
        if len(deduped) >= max_queries:
            break

    return deduped
