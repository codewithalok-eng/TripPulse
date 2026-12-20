from urllib.parse import urlparse

import httpx

from integrations.base import PermanentProviderError, TransientProviderError

from .base import BaseSearchProvider, RawSearchHit


class SerperSearchProvider(BaseSearchProvider):
    """Authorized Google Search SERP provider via Serper.dev API."""

    provider_code = "serper"
    endpoint = "https://google.serper.dev/search"

    def __init__(self, api_key: str, timeout: float = 10.0) -> None:
        if not api_key:
            raise PermanentProviderError("SERPER_API_KEY is required for SerperSearchProvider.")
        self.api_key = api_key
        self.timeout = timeout

    def search(
        self,
        query: str,
        *,
        country: str = "in",
        num_results: int = 10,
    ) -> list[RawSearchHit]:
        try:
            response = httpx.post(
                self.endpoint,
                headers={"X-API-KEY": self.api_key, "Content-Type": "application/json"},
                json={"q": query, "gl": country.lower(), "num": num_results},
                timeout=self.timeout,
            )
            if response.status_code in {401, 403}:
                raise PermanentProviderError("Serper API authentication failed.")
            if response.status_code == 429 or response.status_code >= 500:
                raise TransientProviderError(f"Serper transient error: {response.status_code}")
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise TransientProviderError(f"Serper HTTP request failed: {exc}") from exc

        data = response.json()
        hits: list[RawSearchHit] = []
        for idx, item in enumerate(data.get("organic", [])[:num_results], start=1):
            link = item.get("link")
            if not link:
                continue
            domain = urlparse(link).netloc.lower()
            hits.append(
                RawSearchHit(
                    url=link,
                    title=str(item.get("title") or "")[:500],
                    snippet=str(item.get("snippet") or ""),
                    rank_position=int(item.get("position") or idx),
                    source_domain=domain,
                    raw_metadata={"date": item.get("date")},
                )
            )
        return hits
