"""Incremental deduplicated company news fetcher (Finnhub + yfinance + Google News RSS)."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from datetime import UTC, datetime, timedelta
from urllib.parse import quote_plus

import httpx
import yfinance as yf
from pydantic import BaseModel, Field

from warrenbot.db.repository import StateRepository


class NewsItem(BaseModel):
    title: str
    publisher: str = ""
    published_at: str = ""
    summary: str = ""
    url: str = ""
    is_new: bool = True


class NewsDigest(BaseModel):
    symbol: str
    new_article_count: int = 0
    total_fetched: int = 0
    fresh_articles: list[NewsItem] = Field(default_factory=list)


def _fetch_finnhub_news(symbol: str, api_key: str) -> list[dict[str, str]]:
    now = datetime.now(UTC)
    from_date = (now - timedelta(days=7)).strftime("%Y-%m-%d")
    to_date = now.strftime("%Y-%m-%d")
    try:
        resp = httpx.get(
            "https://finnhub.io/api/v1/company-news",
            params={"symbol": symbol, "from": from_date, "to": to_date, "token": api_key},
            timeout=10.0,
        )
        if resp.status_code != 200:
            return []
        items: list[dict[str, str]] = []
        for row in (resp.json() or [])[:15]:
            ts = row.get("datetime")
            pub_iso = (
                datetime.fromtimestamp(int(ts), tz=UTC).isoformat()
                if isinstance(ts, (int, float)) and ts > 0
                else ""
            )
            items.append(
                {
                    "title": str(row.get("headline") or "").strip(),
                    "publisher": str(row.get("source") or "Finnhub"),
                    "published_at": pub_iso,
                    "summary": str(row.get("summary") or "").strip()[:500],
                    "url": str(row.get("url") or "").strip(),
                }
            )
        return items
    except Exception:
        return []


def _fetch_yfinance_news(symbol: str) -> list[dict[str, str]]:
    try:
        raw_news = yf.Ticker(symbol).news or []
        items: list[dict[str, str]] = []
        for entry in raw_news[:12]:
            content = entry.get("content") if isinstance(entry, dict) else None
            if isinstance(content, dict):
                url_obj = content.get("canonicalUrl") or content.get("clickThroughUrl") or {}
                prov_obj = content.get("provider") or {}
                items.append(
                    {
                        "title": str(content.get("title") or "").strip(),
                        "publisher": str(prov_obj.get("displayName") or "Yahoo Finance"),
                        "published_at": str(content.get("pubDate") or ""),
                        "summary": str(content.get("summary") or "").strip()[:500],
                        "url": str(url_obj.get("url") or "").strip(),
                    }
                )
            elif isinstance(entry, dict) and entry.get("title"):
                items.append(
                    {
                        "title": str(entry.get("title") or "").strip(),
                        "publisher": str(entry.get("publisher") or "Yahoo Finance"),
                        "published_at": "",
                        "summary": "",
                        "url": str(entry.get("link") or "").strip(),
                    }
                )
        return items
    except Exception:
        return []


def _fetch_google_rss_news(symbol: str) -> list[dict[str, str]]:
    q = quote_plus(f"{symbol} stock earnings OR guidance OR SEC")
    url = f"https://news.google.com/rss/search?q={q}&hl=en-US&gl=US&ceid=US:en"
    try:
        resp = httpx.get(
            url,
            headers={"User-Agent": "WarrenBOTfett/2.0"},
            timeout=10.0,
            follow_redirects=True,
        )
        if resp.status_code != 200:
            return []
        root = ET.fromstring(resp.text)
        items: list[dict[str, str]] = []
        for item in root.findall("./channel/item")[:10]:
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            pub = (item.findtext("pubDate") or "").strip()
            src_el = item.find("source")
            src = (src_el.text or "Google News").strip() if src_el is not None else "Google News"
            if title:
                items.append(
                    {
                        "title": title,
                        "publisher": src,
                        "published_at": pub,
                        "summary": "",
                        "url": link,
                    }
                )
        return items
    except Exception:
        return []


def fetch_incremental_news(
    repo: StateRepository,
    symbol: str,
    finnhub_api_key: str | None = None,
    max_items: int = 12,
) -> NewsDigest:
    """Fetch recent news for `symbol` and filter out articles already read in prior runs."""
    clean_sym = symbol.strip().upper().replace("_US_EQ", "").replace("_", "-")
    collected: list[dict[str, str]] = []
    if finnhub_api_key:
        collected.extend(_fetch_finnhub_news(clean_sym, finnhub_api_key))
    collected.extend(_fetch_yfinance_news(clean_sym))
    if len(collected) < 4:
        collected.extend(_fetch_google_rss_news(clean_sym))

    # Deduplicate within batch by title/url
    deduped: list[dict[str, str]] = []
    seen_keys: set[str] = set()
    for art in collected:
        key = (art.get("url") or art.get("title") or "").strip().lower()
        if not key or key in seen_keys:
            continue
        seen_keys.add(key)
        deduped.append(art)

    unseen = repo.filter_unseen_articles(clean_sym, deduped)
    fresh_models = [
        NewsItem(
            title=a.get("title", ""),
            publisher=a.get("publisher", ""),
            published_at=a.get("published_at", ""),
            summary=a.get("summary", ""),
            url=a.get("url", ""),
            is_new=True,
        )
        for a in unseen[:max_items]
    ]
    return NewsDigest(
        symbol=clean_sym,
        new_article_count=len(fresh_models),
        total_fetched=len(deduped),
        fresh_articles=fresh_models,
    )
