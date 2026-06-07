"""Financial-news retrieval used as a grounding source for the Q&A agent.

Primary path is the Yahoo Finance news API (JSON, no key). If that fails we
fall back to scraping the Google News RSS feed for the ticker, which is stable
and lightweight. Both paths return a normalised ``list[NewsItem]``.
"""
from __future__ import annotations

import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import httpx

from app.config import get_settings
from app.schemas import NewsItem

settings = get_settings()


def _yahoo_news(symbol: str, limit: int) -> list[NewsItem]:
    url = "https://query1.finance.yahoo.com/v1/finance/search"
    headers = {"User-Agent": settings.news_user_agent}
    with httpx.Client(timeout=settings.request_timeout_s, headers=headers) as client:
        resp = client.get(url, params={"q": symbol, "newsCount": limit})
        resp.raise_for_status()
        payload = resp.json()
    items: list[NewsItem] = []
    for n in payload.get("news", [])[:limit]:
        pub = n.get("providerPublishTime")
        items.append(
            NewsItem(
                title=n.get("title", "Untitled"),
                url=n.get("link", ""),
                source=n.get("publisher", "Yahoo Finance"),
                published=(
                    datetime.fromtimestamp(pub, tz=timezone.utc) if pub else None
                ),
            )
        )
    if not items:
        raise RuntimeError("Yahoo news empty")
    return items


def _google_news_rss(symbol: str, limit: int) -> list[NewsItem]:
    url = "https://news.google.com/rss/search"
    query = f"{symbol} stock when:7d"
    headers = {"User-Agent": settings.news_user_agent}
    with httpx.Client(timeout=settings.request_timeout_s, headers=headers) as client:
        resp = client.get(url, params={"q": query, "hl": "en-US", "gl": "US"})
        resp.raise_for_status()
        root = ET.fromstring(resp.text)
    items: list[NewsItem] = []
    for entry in root.findall(".//item")[:limit]:
        title = entry.findtext("title", default="Untitled")
        link = entry.findtext("link", default="")
        source_el = entry.find("source")
        source = source_el.text if source_el is not None and source_el.text else "Google News"
        pub_raw = entry.findtext("pubDate")
        published = None
        if pub_raw:
            try:
                published = parsedate_to_datetime(pub_raw)
            except (TypeError, ValueError):
                published = None
        items.append(NewsItem(title=title, url=link, source=source, published=published))
    return items


def get_news(symbol: str, limit: int | None = None) -> list[NewsItem]:
    limit = limit or settings.max_news_items
    symbol = symbol.upper().strip()
    for name, fn in (("yahoo", _yahoo_news), ("google_rss", _google_news_rss)):
        try:
            return fn(symbol, limit)
        except Exception:  # noqa: BLE001 - keep falling back
            continue
    return []  # news is non-critical grounding; empty is acceptable
