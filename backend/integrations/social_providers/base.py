from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass(frozen=True)
class RawSocialPost:
    """Normalized public social/video travel post returned by an authorized social API."""

    url: str
    title: str
    content: str
    author_name: str
    platform: str
    social_profile_url: str = ""
    published_at: datetime | None = None
    raw_metadata: dict[str, Any] = field(default_factory=dict)


class BaseSocialProvider(ABC):
    """Interface for authorized public social/video APIs (e.g., YouTube Data API v3)."""

    provider_code: str

    @abstractmethod
    def fetch_public_posts(
        self,
        query: str,
        *,
        max_results: int = 10,
    ) -> list[RawSocialPost]:
        """Retrieve permitted public posts or video descriptions."""
