from datetime import datetime
from zoneinfo import ZoneInfo

from .base import BaseSocialProvider, RawSocialPost


class MockSocialProvider(BaseSocialProvider):
    """Deterministic public social/video tour announcement provider for offline dev/tests."""

    provider_code = "mock_social"

    def fetch_public_posts(
        self,
        query: str,
        *,
        max_results: int = 10,
    ) -> list[RawSocialPost]:
        ist = ZoneInfo("Asia/Kolkata")
        posts = [
            RawSocialPost(
                url="https://www.youtube.com/watch?v=nexusLkoDec26",
                title="Ayodhya Kashi Lucknow 30 Pax Group Yatra | Dec 24 Departure - Awadh Yatra Vlogs",
                content=(
                    "YouTube Channel: Awadh Yatra Vlogs\n"
                    "Official Booking Desk: Awadh Spiritual Tours & Travels (Coordinator: Vivek Tiwari)\n"
                    "Call: +91-9415002233 | WhatsApp: +91-9415002244 | Email: bookings@awadhyatravlogs.example\n"
                    "Channel Profile: https://www.youtube.com/@awadhyatravlogs\n\n"
                    "Announcing our winter special Ayodhya, Lucknow & Varanasi group tour departing "
                    "on 24 December 2026 for 30 senior pilgrims.\n"
                    "Day 1 (24 Dec 2026): Arrive in Lucknow railway station (Charbagh) by morning train. "
                    "Full day Bada Imambara & Residency sightseeing. Night 1: Confirmed overnight hotel stay in Lucknow.\n"
                    "Day 2 (25 Dec 2026): Morning departure from Lucknow to Ayodhya for Ram Mandir darshan."
                ),
                author_name="Awadh Yatra Vlogs",
                platform="youtube",
                social_profile_url="https://www.youtube.com/@awadhyatravlogs",
                published_at=datetime(2026, 12, 4, 11, 30, tzinfo=ist),
                raw_metadata={"platform": "youtube", "engagement": {"views": 18400}},
            ),
            RawSocialPost(
                url="https://www.facebook.com/groups/indiagrouptours/posts/9826123401",
                title="Public Group Post: North India Heritage Coach Tour (22 Guests) - Lucknow 1 Night Halt",
                content=(
                    "Posted by Ganga Heritage Holidays on India Group Tours (Public Community)\n"
                    "Page: https://www.facebook.com/gangaheritageholidays\n"
                    "Phone / WhatsApp: +91-9839554411 | Contact Person: Sunita Mishra\n\n"
                    "Confirmed 22-traveller heritage AC coach tour from Agra to Ayodhya and Varanasi "
                    "starting 26 December 2026.\n"
                    "The group halts for 1 night hotel accommodation in Lucknow on 27 December 2026 "
                    "before proceeding to Ayodhya."
                ),
                author_name="Ganga Heritage Holidays",
                platform="facebook",
                social_profile_url="https://www.facebook.com/gangaheritageholidays",
                published_at=datetime(2026, 12, 5, 16, 15, tzinfo=ist),
                raw_metadata={"platform": "facebook", "engagement": {"reactions": 142, "shares": 28}},
            ),
        ]

        q_lower = query.lower()
        if "goa" in q_lower or "mumbai" in q_lower:
            posts.append(
                RawSocialPost(
                    url="https://www.instagram.com/reel/goaNewYear2026/",
                    title="Mumbai to Goa Beach Group Trip Dec 2026",
                    content="5N/6D beach party batch starting 24 December 2026 from Mumbai to Goa.",
                    author_name="Konkan Trips",
                    platform="instagram",
                    social_profile_url="https://www.instagram.com/konkantrips",
                    published_at=datetime(2026, 12, 2, 18, 0, tzinfo=ist),
                    raw_metadata={"platform": "instagram"},
                )
            )
        return posts[:max_results]
