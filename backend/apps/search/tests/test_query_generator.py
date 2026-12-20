from datetime import date

import pytest

from apps.hotels.models import HotelKeyword, HotelSearchConfiguration, KeywordCategory
from apps.hotels.tests.factories import HotelProfileFactory
from apps.search.services.query_generator import generate_queries_for_hotel


@pytest.mark.django_db
def test_dynamic_query_generator_produces_high_intent_lucknow_queries():
    hotel = HotelProfileFactory(
        name="Hotel Nexus",
        city="Lucknow",
        state="Uttar Pradesh",
        nearby_landmark="Charbagh Railway Station",
    )
    config = HotelSearchConfiguration.objects.create(
        organization=hotel.organization,
        hotel=hotel,
        target_start_date=date(2026, 12, 20),
        target_end_date=date(2026, 12, 30),
        min_group_size=5,
        max_group_size=40,
        nearby_cities=["Ayodhya", "Varanasi", "Kanpur"],
        travel_categories=["group tour", "pilgrimage"],
    )
    for kw in [
        "Lucknow tour",
        "Ayodhya tour",
        "Varanasi tour",
        "Nepal tour",
        "North India tour",
        "Charbagh",
        "Uttar Pradesh group tour",
    ]:
        HotelKeyword.objects.create(
            organization=hotel.organization,
            hotel=hotel,
            keyword=kw,
            category=KeywordCategory.CUSTOM,
        )

    queries = generate_queries_for_hotel(hotel=hotel, config=config, max_queries=10)
    texts = [q.text for q in queries]

    assert len(queries) == 10
    assert len({t.lower() for t in texts}) == len(texts)  # No duplicates
    assert "Lucknow group tour package December 2026" in texts
    assert "Ayodhya tour via Lucknow December 2026" in texts
    assert "Delhi to Varanasi tour via Lucknow December 2026" in texts
    assert any("December 2026" in t for t in texts)
