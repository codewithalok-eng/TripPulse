import httpx
import pytest
import respx

from integrations.base import PermanentProviderError, TransientProviderError
from integrations.social_providers import (
    MockSocialProvider,
    YouTubeSocialProvider,
    get_social_provider,
)


@respx.mock
def test_youtube_social_provider_fetches_full_descriptions_and_handles_errors():
    with pytest.raises(PermanentProviderError):
        YouTubeSocialProvider(api_key="")

    provider = YouTubeSocialProvider(api_key="yt-test-key")
    respx.get("https://www.googleapis.com/youtube/v3/search").mock(
        return_value=httpx.Response(
            200,
            json={"items": [{"id": {"videoId": "abc123XYZ"}}]},
        )
    )
    respx.get("https://www.googleapis.com/youtube/v3/videos").mock(
        return_value=httpx.Response(
            200,
            json={
                "items": [
                    {
                        "id": "abc123XYZ",
                        "snippet": {
                            "title": "Lucknow Ayodhya 25 Pax Group Tour Dec 2026",
                            "description": "Night 1 stay near Charbagh Lucknow. Call +91-9839001122.",
                            "channelTitle": "Kashi Yatra Channel",
                            "channelId": "UC_KASHI_01",
                            "publishedAt": "2026-12-01T12:00:00Z",
                        },
                        "statistics": {"viewCount": "5400"},
                    }
                ]
            },
        )
    )

    posts = provider.fetch_public_posts("Lucknow group tour December 2026", max_results=5)
    assert len(posts) == 1
    assert posts[0].url == "https://www.youtube.com/watch?v=abc123XYZ"
    assert posts[0].platform == "youtube"
    assert posts[0].author_name == "Kashi Yatra Channel"
    assert posts[0].social_profile_url == "https://www.youtube.com/channel/UC_KASHI_01"
    assert "Charbagh Lucknow" in posts[0].content

    respx.get("https://www.googleapis.com/youtube/v3/search").mock(return_value=httpx.Response(429))
    with pytest.raises(TransientProviderError):
        provider.fetch_public_posts("Lucknow tour")

    respx.get("https://www.googleapis.com/youtube/v3/search").mock(return_value=httpx.Response(403))
    with pytest.raises(PermanentProviderError):
        provider.fetch_public_posts("Lucknow tour")


def test_mock_social_provider_and_factory():
    provider = get_social_provider("mock_social")
    assert isinstance(provider, MockSocialProvider)
    posts = provider.fetch_public_posts("Lucknow group tour December 2026")
    platforms = {p.platform for p in posts}
    assert {"youtube", "facebook"}.issubset(platforms)
