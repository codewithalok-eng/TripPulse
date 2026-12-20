from datetime import datetime
from typing import Any

import httpx
from dateutil import parser as date_parser

from integrations.base import PermanentProviderError, TransientProviderError

from .base import BaseSocialProvider, RawSocialPost


class YouTubeSocialProvider(BaseSocialProvider):
    """Authorized public video discovery via official YouTube Data API v3."""

    provider_code = "youtube"
    search_endpoint = "https://www.googleapis.com/youtube/v3/search"
    videos_endpoint = "https://www.googleapis.com/youtube/v3/videos"

    def __init__(self, api_key: str, timeout: float = 10.0) -> None:
        if not api_key:
            raise PermanentProviderError("YOUTUBE_API_KEY is required for YouTubeSocialProvider.")
        self.api_key = api_key
        self.timeout = timeout

    def _get_json(self, url: str, params: dict[str, Any]) -> dict[str, Any]:
        try:
            response = httpx.get(url, params=params, timeout=self.timeout)
            if response.status_code in {401, 403}:
                raise PermanentProviderError(
                    f"YouTube Data API authorization failed (HTTP {response.status_code})."
                )
            if response.status_code == 429 or response.status_code >= 500:
                raise TransientProviderError(
                    f"YouTube Data API transient error: {response.status_code}"
                )
            response.raise_for_status()
            return response.json()
        except httpx.HTTPError as exc:
            raise TransientProviderError(f"YouTube Data API request failed: {exc}") from exc

    def fetch_public_posts(
        self,
        query: str,
        *,
        max_results: int = 10,
    ) -> list[RawSocialPost]:
        capped = max(1, min(max_results, 25))
        search_data = self._get_json(
            self.search_endpoint,
            {
                "part": "snippet",
                "q": query,
                "type": "video",
                "regionCode": "IN",
                "maxResults": capped,
                "key": self.api_key,
            },
        )
        items = search_data.get("items", [])
        video_ids = [
            item.get("id", {}).get("videoId")
            for item in items
            if item.get("id", {}).get("videoId")
        ]
        if not video_ids:
            return []

        # Fetch full untruncated descriptions & stats via videos.list
        details_data = self._get_json(
            self.videos_endpoint,
            {
                "part": "snippet,statistics",
                "id": ",".join(video_ids),
                "key": self.api_key,
            },
        )
        posts: list[RawSocialPost] = []
        for item in details_data.get("items", []):
            vid = item.get("id")
            if not vid:
                continue
            snippet = item.get("snippet", {})
            title = str(snippet.get("title") or "").strip()[:500]
            description = str(snippet.get("description") or "").strip()
            channel_title = str(snippet.get("channelTitle") or "").strip()
            channel_id = str(snippet.get("channelId") or "").strip()
            published_raw = snippet.get("publishedAt")
            published_at: datetime | None = None
            if published_raw:
                try:
                    published_at = date_parser.parse(str(published_raw))
                except (ValueError, TypeError):
                    published_at = None

            full_text = "\n".join(
                part
                for part in (
                    f"YouTube Channel: {channel_title}" if channel_title else "",
                    f"Video Title: {title}",
                    description,
                )
                if part
            )
            profile_url = (
                f"https://www.youtube.com/channel/{channel_id}" if channel_id else ""
            )
            posts.append(
                RawSocialPost(
                    url=f"https://www.youtube.com/watch?v={vid}",
                    title=title,
                    content=full_text,
                    author_name=channel_title,
                    platform="youtube",
                    social_profile_url=profile_url,
                    published_at=published_at,
                    raw_metadata={
                        "video_id": vid,
                        "channel_id": channel_id,
                        "statistics": item.get("statistics", {}),
                    },
                )
            )
        return posts
