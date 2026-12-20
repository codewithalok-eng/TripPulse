from urllib.parse import urlparse

import httpx

from integrations.base import PermanentProviderError, TransientProviderError

from .base import BaseSearchProvider, RawSearchHit


class GoogleCustomSearchProvider(BaseSearchProvider):
    """Authorized Google Custom Search JSON API provider."""

    provider_code = "google_cse"
    endpoint = "https://www.googleapis.com/customsearch/v1"

    def __init__(self, api_key: str, cx: str, timeout: float = 10.0) -> None:
        if not api_key or not cx:
            raise PermanentProviderError(
                "GOOGLE_CSE_API_KEY and GOOGLE_CSE_CX are required for GoogleCustomSearchProvider."
            )
        self.api_key = api_key
        self.cx = cx
        self.timeout = timeout

    def search(
        self,
        query: str,
        *,
        country: str = "in",
        num_results: int = 10,
    ) -> list[RawSearchHit]:
        capped = min(max(num_results, 1), 10)
        try:
            response = httpx.get(
                self.endpoint,
                params={
                    "key": self.api_key,
                    "cx": self.cx,
                    "q": query,
                    "gl": country.lower(),
                    "num": capped,
                },
                timeout=self.timeout,
            )
            if response.status_code in {400, 401, 403}:
                raise PermanentProviderError(f"Google CSE rejected request: {response.status_code}")
            if response.status_code == 429 or response.status_code >= 500:
                raise TransientProviderError(f"Google CSE transient error: {response.status_code}")
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise TransientProviderError(f"Google CSE HTTP request failed: {exc}") from exc

        data = response.json()
        hits: list[RawSearchHit] = []
        for idx, item in enumerate(data.get("items", []), start=1):
            link = item.get("link")
            if not link:
                continue
            domain = urlparse(link).netloc.lower()
            hits.append(
                RawSearchHit(
                    url=link,
                    title=str(item.get("title") or "")[:500],
                    snippet=str(item.get("snippet") or ""),
                    rank_position=idx,
                    source_domain=domain,
                )
            )
        return hits
