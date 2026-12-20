from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import httpx
from bs4 import BeautifulSoup
from dateutil import parser as date_parser
from django.conf import settings
from django.core.cache import cache

from integrations.base import TransientProviderError


@dataclass(frozen=True)
class FetchedDocument:
    url: str
    http_status: int | None
    content_type: str
    body: str
    robots_allowed: bool = True


@dataclass(frozen=True)
class ParsedAdvertisementContent:
    title: str
    clean_text: str
    raw_html: str
    published_at: datetime | None
    metadata: dict


class BasePageFetcher(ABC):
    """Interface for fetching permitted public web pages."""

    @abstractmethod
    def fetch(self, url: str, *, respects_robots_txt: bool = True) -> FetchedDocument:
        """Fetch public content at URL while honoring robots.txt policies."""


class HttpxPageFetcher(BasePageFetcher):
    """Polite HTTP page fetcher honoring robots.txt and rate limits."""

    def __init__(self, user_agent: str | None = None, timeout: float = 10.0) -> None:
        self.user_agent = user_agent or getattr(
            settings, "CRAWLER_USER_AGENT", "TripPulseBot/1.0"
        )
        self.timeout = timeout

    def _is_allowed_by_robots(self, url: str) -> bool:
        parsed = urlparse(url)
        robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
        cache_key = f"robots_txt:{parsed.netloc.lower()}"
        robots_body = cache.get(cache_key)

        if robots_body is None:
            try:
                resp = httpx.get(
                    robots_url,
                    headers={"User-Agent": self.user_agent},
                    timeout=5.0,
                    follow_redirects=True,
                )
                robots_body = resp.text if resp.status_code == 200 else ""
            except httpx.HTTPError:
                # Fail open only on transient robots fetch network issue? Safer: treat empty if unreachable
                robots_body = ""
            cache.set(cache_key, robots_body, timeout=3600)

        if not robots_body:
            return True

        rp = RobotFileParser()
        rp.parse(robots_body.splitlines())
        return rp.can_fetch(self.user_agent, url)

    def fetch(self, url: str, *, respects_robots_txt: bool = True) -> FetchedDocument:
        if respects_robots_txt and not self._is_allowed_by_robots(url):
            return FetchedDocument(
                url=url,
                http_status=None,
                content_type="",
                body="",
                robots_allowed=False,
            )

        try:
            response = httpx.get(
                url,
                headers={"User-Agent": self.user_agent, "Accept": "text/html,application/xhtml+xml"},
                timeout=self.timeout,
                follow_redirects=True,
            )
        except httpx.HTTPError as exc:
            raise TransientProviderError(f"HTTP fetch error for {url}: {exc}") from exc

        if response.status_code == 429 or response.status_code >= 500:
            raise TransientProviderError(
                f"Upstream returned {response.status_code} for {url}"
            )

        return FetchedDocument(
            url=str(response.url),
            http_status=response.status_code,
            content_type=response.headers.get("Content-Type", ""),
            body=response.text if response.status_code == 200 else "",
            robots_allowed=True,
        )


class MockPageFetcher(BasePageFetcher):
    """Deterministic HTML page fetcher for offline development and tests."""

    DEFAULT_PAGES: dict[str, str] = {
        "https://example-travels.test/tours/delhi-varanasi-ayodhya-dec-2026": """
        <html>
          <head>
            <title>Delhi to Varanasi and Ayodhya Group Tour - December 2026 | Bharat Yatra Travels</title>
            <meta property="article:published_time" content="2026-12-01T10:00:00+05:30" />
          </head>
          <body>
            <header><nav>Home | Packages | Contact</nav></header>
            <main>
              <h1>Delhi to Varanasi and Ayodhya Group Tour - December 2026</h1>
              <p>Organized by Bharat Yatra Travels.</p>
              <p>
                Group tour from Delhi to Varanasi and Ayodhya starting on 22 December 2026.
                The group will travel through Lucknow.
                We are expecting approximately 20 travellers.
              </p>
            </main>
            <script>console.log('ignored');</script>
          </body>
        </html>
        """,
        "https://awadh-holidays.test/packages/lucknow-ayodhya-group-dec-2026": """
        <html>
          <head>
            <title>Lucknow &amp; Ayodhya Spiritual Group Package - Dec 2026</title>
            <meta property="article:published_time" content="2026-12-03T09:30:00+05:30" />
          </head>
          <body>
            <main>
              <h1>Lucknow &amp; Ayodhya Spiritual Group Package (25 Pax)</h1>
              <p>Operated by Awadh Holidays Pvt Ltd (Contact: Rajesh Verma).</p>
              <p>
                5N/6D North India tour with 2 nights hotel stay in Lucknow near Charbagh
                starting 23 December 2026.
              </p>
              <p>For group bookings call +91-9839001122 or email groups@awadhholidays.example.</p>
            </main>
          </body>
        </html>
        """,
    }

    def __init__(self, pages: dict[str, FetchedDocument] | None = None) -> None:
        self._pages = pages or {}

    def fetch(self, url: str, *, respects_robots_txt: bool = True) -> FetchedDocument:
        if url in self._pages:
            return self._pages[url]
        html = self.DEFAULT_PAGES.get(url)
        if html is None:
            return FetchedDocument(
                url=url,
                http_status=404,
                content_type="text/html",
                body="",
                robots_allowed=True,
            )
        return FetchedDocument(
            url=url,
            http_status=200,
            content_type="text/html; charset=utf-8",
            body=html,
            robots_allowed=True,
        )


def get_page_fetcher() -> BasePageFetcher:
    """Resolve configured page fetcher (defaults to MockPageFetcher when SEARCH_PROVIDER=mock)."""
    provider_mode = getattr(settings, "SEARCH_PROVIDER", "mock").lower()
    if provider_mode == "mock":
        return MockPageFetcher()
    return HttpxPageFetcher()


def parse_advertisement_html(
    *,
    raw_body: str,
    fallback_title: str = "",
    fallback_snippet: str = "",
) -> ParsedAdvertisementContent:
    """Extract clean readable text, title, and publication timestamp from HTML."""
    if not raw_body.strip():
        return ParsedAdvertisementContent(
            title=fallback_title.strip()[:500],
            clean_text=fallback_snippet.strip(),
            raw_html="",
            published_at=None,
            metadata={"used_fallback_snippet": True},
        )

    soup = BeautifulSoup(raw_body, "lxml")
    for tag in soup(["script", "style", "noscript", "svg", "nav", "footer"]):
        tag.decompose()

    title = ""
    og_title = soup.find("meta", attrs={"property": "og:title"})
    if og_title and og_title.get("content"):
        title = str(og_title["content"]).strip()
    elif soup.title and soup.title.string:
        title = soup.title.string.strip()
    elif soup.find("h1"):
        title = soup.find("h1").get_text(" ", strip=True)
    title = (title or fallback_title).strip()[:500]

    published_at: datetime | None = None
    pub_meta = (
        soup.find("meta", attrs={"property": "article:published_time"})
        or soup.find("meta", attrs={"name": "pubdate"})
        or soup.find("time", attrs={"datetime": True})
    )
    raw_date = ""
    if pub_meta:
        raw_date = str(pub_meta.get("content") or pub_meta.get("datetime") or "").strip()
    if raw_date:
        try:
            published_at = date_parser.parse(raw_date)
        except (ValueError, TypeError):
            published_at = None

    lines = [
        " ".join(line.split())
        for line in soup.get_text("\n").splitlines()
        if line.strip()
    ]
    clean_text = "\n".join(lines) or fallback_snippet.strip()

    return ParsedAdvertisementContent(
        title=title,
        clean_text=clean_text,
        raw_html=raw_body[:100_000],
        published_at=published_at,
        metadata={"char_count": len(clean_text)},
    )
