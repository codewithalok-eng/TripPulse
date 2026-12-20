from .base import BaseSearchProvider, RawSearchHit


class MockSearchProvider(BaseSearchProvider):
    """Deterministic search provider returning realistic travel ads for offline dev/tests."""

    provider_code = "mock"

    def __init__(self, custom_hits: list[RawSearchHit] | None = None) -> None:
        self._custom_hits = custom_hits

    def search(
        self,
        query: str,
        *,
        country: str = "in",
        num_results: int = 10,
    ) -> list[RawSearchHit]:
        if self._custom_hits is not None:
            return self._custom_hits[:num_results]

        q_lower = query.lower()
        hits = [
            RawSearchHit(
                url="https://example-travels.test/tours/delhi-varanasi-ayodhya-dec-2026?utm_source=search",
                title="Delhi to Varanasi and Ayodhya Group Tour - December 2026",
                snippet=(
                    "Group tour from Delhi to Varanasi and Ayodhya starting on "
                    "22 December 2026. The group will travel through Lucknow. "
                    "We are expecting approximately 20 travellers."
                ),
                rank_position=1,
                source_domain="example-travels.test",
            ),
            RawSearchHit(
                url="https://awadh-holidays.test/packages/lucknow-ayodhya-group-dec-2026",
                title="Lucknow & Ayodhya Spiritual Group Package - Dec 2026 (25 Pax)",
                snippet=(
                    "5N/6D North India tour with 2 nights hotel stay near Charbagh, Lucknow "
                    "starting 23 December 2026. Call +91-9839001122 for group bookings."
                ),
                rank_position=2,
                source_domain="awadh-holidays.test",
            ),
        ]
        if "varanasi" in q_lower and "lucknow" not in q_lower:
            hits.append(
                RawSearchHit(
                    url="https://kashi-tours.test/varanasi-only-dec-2026",
                    title="Varanasi Weekend Yatra Dec 2026",
                    snippet="2-day Varanasi darshan package by train.",
                    rank_position=3,
                    source_domain="kashi-tours.test",
                )
            )
        return hits[:num_results]
