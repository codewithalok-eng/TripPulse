import httpx
import pytest
import respx

from integrations.base import PermanentProviderError, TransientProviderError
from integrations.search_providers import GoogleCustomSearchProvider, SerperSearchProvider


@respx.mock
def test_serper_search_provider_parses_results_and_handles_errors():
    provider = SerperSearchProvider(api_key="test-serper-key")

    respx.post("https://google.serper.dev/search").mock(
        return_value=httpx.Response(
            200,
            json={
                "organic": [
                    {
                        "title": "Delhi to Ayodhya via Lucknow Group Tour",
                        "link": "https://tours.example.in/ayodhya-lucknow-dec",
                        "snippet": "20 travellers group tour departing Dec 22, 2026.",
                        "position": 1,
                        "date": "2026-12-01",
                    }
                ]
            },
        )
    )
    hits = provider.search("Delhi to Varanasi tour via Lucknow December 2026")
    assert len(hits) == 1
    assert hits[0].source_domain == "tours.example.in"
    assert hits[0].rank_position == 1

    respx.post("https://google.serper.dev/search").mock(return_value=httpx.Response(429))
    with pytest.raises(TransientProviderError):
        provider.search("Lucknow tour")

    respx.post("https://google.serper.dev/search").mock(return_value=httpx.Response(401))
    with pytest.raises(PermanentProviderError):
        provider.search("Lucknow tour")


@respx.mock
def test_google_cse_search_provider_parses_results_and_requires_credentials():
    with pytest.raises(PermanentProviderError):
        GoogleCustomSearchProvider(api_key="", cx="")

    provider = GoogleCustomSearchProvider(api_key="test-key", cx="test-cx")
    respx.get("https://www.googleapis.com/customsearch/v1").mock(
        return_value=httpx.Response(
            200,
            json={
                "items": [
                    {
                        "title": "Lucknow Group Tour December 2026",
                        "link": "https://travel.example.org/lucknow-package",
                        "snippet": "Overnight stay in Lucknow near Charbagh.",
                    }
                ]
            },
        )
    )
    hits = provider.search("Lucknow tour December 2026")
    assert len(hits) == 1
    assert hits[0].source_domain == "travel.example.org"
