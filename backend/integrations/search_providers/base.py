from abc import ABC, abstractmethod
from datetime import datetime

from pydantic import BaseModel, HttpUrl


class RawSearchHit(BaseModel):
    """Normalized search result returned by any search provider adapter."""

    url: HttpUrl
    title: str
    snippet: str = ""
    rank_position: int
    source_domain: str = ""
    published_at: datetime | None = None
    raw_metadata: dict = {}


class BaseSearchProvider(ABC):
    """Provider-independent interface for authorized travel ad discovery."""

    provider_code: str

    @abstractmethod
    def search(
        self,
        query: str,
        *,
        country: str = "in",
        num_results: int = 10,
    ) -> list[RawSearchHit]:
        """Execute a search query against an authorized search API."""
