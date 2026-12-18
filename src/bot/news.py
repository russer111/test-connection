"""RSS/Atom ingestion primitives with source provenance and deterministic triage."""
from __future__ import annotations

import asyncio
import hashlib
import html
import logging
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import httpx
import yaml

logger = logging.getLogger("bot.news")

_TRACKING_PARAMS = {"fbclid", "gclid", "ref", "source"}
_CRITICAL_TERMS = (
    "exploit", "hacked", "hack attack", "drained", "stolen funds", "security breach",
    "critical vulnerability", "chain halted", "network halted", "withdrawals suspended",
    "insolvency", "bankruptcy", "depeg",
)
_HIGH_TERMS = (
    "outage", "halt", "suspended", "vulnerability", "lawsuit", "investigation",
    "regulatory action", "sanctions", "delisting", "etf approval", "protocol upgrade",
    "hard fork", "bridge attack",
)
_TAG_TERMS = {
    "BTC": ("bitcoin", "btc"),
    "THORCHAIN": ("thorchain", "rune", "thor"),
    "DEFI": ("defi", "liquidity pool", "dex", "yield"),
    "STABLECOIN": ("stablecoin", "usdt", "usdc", "depeg"),
    "EXCHANGE": ("exchange", "binance", "coinbase", "kraken"),
    "REGULATION": ("regulation", "sec", "cftc", "mica", "lawsuit"),
    "SECURITY": ("exploit", "hack", "vulnerability", "breach", "drained"),
}


@dataclass(frozen=True, slots=True)
class NewsSource:
    source_id: str
    name: str
    feed_url: str
    source_type: str
    trust_tier: str
    enabled: bool = True


@dataclass(frozen=True, slots=True)
class NewsItem:
    fingerprint: str
    source_id: str
    source_name: str
    source_type: str
    trust_tier: str
    title: str
    url: str
    summary: str
    published_at: datetime | None
    fetched_at: datetime
    timestamp_quality: str
    tags: tuple[str, ...]
    severity: str
    impact_score: int


@dataclass(frozen=True, slots=True)
class NewsSourceResult:
    source_id: str
    source_name: str
    source_type: str
    trust_tier: str
    status: str
    attempted_at: datetime
    http_status: int | None
    item_count: int
    latest_published_at: datetime | None
    error_code: str | None


@dataclass(frozen=True, slots=True)
class NewsFetchResult:
    items: tuple[NewsItem, ...]
    errors: tuple[str, ...]
    source_results: tuple[NewsSourceResult, ...] = ()


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() in {"script", "style"}:
            self._skip += 1

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in {"script", "style"} and self._skip:
            self._skip -= 1

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self.parts.append(data)


def _plain_text(value: str, limit: int = 1200) -> str:
    parser = _TextExtractor()
    try:
        parser.feed(value)
        parser.close()
        text = " ".join(" ".join(parser.parts).split())
    except Exception:
        text = " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())
    return text[:limit]


def canonicalize_url(value: str) -> str:
    parsed = urlsplit(value.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return ""
    query = [
        (key, val) for key, val in parse_qsl(parsed.query, keep_blank_values=True)
        if not key.lower().startswith("utm_") and key.lower() not in _TRACKING_PARAMS
    ]
    return urlunsplit((
        parsed.scheme.lower(),
        parsed.netloc.lower(),
        parsed.path.rstrip("/") or "/",
        urlencode(sorted(query)),
        "",
    ))


def _parse_timestamp(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = parsedate_to_datetime(value)
    except (TypeError, ValueError, OverflowError):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except (TypeError, ValueError, OverflowError):
            return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def _child_text(element: ET.Element, names: set[str]) -> str:
    for child in element.iter():
        if child is element or _local_name(child.tag) not in names:
            continue
        if child.text and child.text.strip():
            return child.text.strip()
    return ""


def _entry_link(entry: ET.Element) -> str:
    for child in entry:
        if _local_name(child.tag) != "link":
            continue
        href = child.attrib.get("href")
        if href:
            rel = child.attrib.get("rel", "alternate")
            if rel == "alternate":
                return href
        if child.text and child.text.strip():
            return child.text.strip()
    return _child_text(entry, {"guid", "id"})


def _matches_term(text: str, term: str) -> bool:
    if len(term) <= 4:
        return re.search(rf"(?<!\w){re.escape(term)}(?!\w)", text) is not None
    return term in text


def _triage(title: str, summary: str) -> tuple[tuple[str, ...], str, int]:
    text = f"{title} {summary}".lower()
    tags = tuple(
        tag for tag, terms in _TAG_TERMS.items() if any(_matches_term(text, term) for term in terms)
    )
    if any(term in text for term in _CRITICAL_TERMS):
        return tags, "critical_review", 95
    if any(term in text for term in _HIGH_TERMS):
        return tags, "high_review", 70
    if tags:
        return tags, "monitor", 35
    return tags, "routine", 10


def load_news_sources(path: str | Path) -> tuple[NewsSource, ...]:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    sources: list[NewsSource] = []
    for item in raw.get("sources", []):
        source = NewsSource(
            source_id=str(item["id"]),
            name=str(item["name"]),
            feed_url=canonicalize_url(str(item["url"])),
            source_type=str(item["type"]),
            trust_tier=str(item["trust_tier"]),
            enabled=bool(item.get("enabled", True)),
        )
        if not source.source_id or not source.feed_url:
            raise ValueError("News source requires an id and a valid HTTP(S) feed URL.")
        sources.append(source)
    if len({source.source_id for source in sources}) != len(sources):
        raise ValueError("News source ids must be unique.")
    return tuple(sources)


def parse_feed(
    payload: bytes,
    source: NewsSource,
    fetched_at: datetime | None = None,
) -> tuple[NewsItem, ...]:
    fetched = fetched_at or datetime.now(UTC)
    if fetched.tzinfo is None:
        fetched = fetched.replace(tzinfo=UTC)
    if len(payload) > 3_000_000:
        raise ValueError("Feed exceeds the 3 MB ingestion limit.")
    if b"<!DOCTYPE" in payload.upper() or b"<!ENTITY" in payload.upper():
        raise ValueError("DTD and entity declarations are not allowed in feeds.")
    try:
        root = ET.fromstring(payload)
    except ET.ParseError as exc:
        raise ValueError("Feed is not valid RSS/Atom XML.") from exc

    entries = [
        element for element in root.iter()
        if _local_name(element.tag) in {"item", "entry"}
    ]
    items: list[NewsItem] = []
    seen: set[str] = set()
    for entry in entries[:100]:
        title = _plain_text(_child_text(entry, {"title"}), 300)
        url = canonicalize_url(_entry_link(entry))
        if not title or not url:
            continue
        summary_raw = _child_text(entry, {"description", "summary", "encoded", "content"})
        summary = _plain_text(summary_raw)
        published_raw = _child_text(entry, {"pubdate", "published", "updated", "date"})
        published = _parse_timestamp(published_raw)
        fingerprint = hashlib.sha256(
            re.sub(r"\W+", " ", title.lower()).strip().encode("utf-8")
        ).hexdigest()
        dedup_key = f"{source.source_id}:{fingerprint}"
        if dedup_key in seen:
            continue
        seen.add(dedup_key)
        tags, severity, impact = _triage(title, summary)
        items.append(NewsItem(
            fingerprint=fingerprint,
            source_id=source.source_id,
            source_name=source.name,
            source_type=source.source_type,
            trust_tier=source.trust_tier,
            title=title,
            url=url,
            summary=summary,
            published_at=published,
            fetched_at=fetched,
            timestamp_quality="publisher_timestamp" if published else "unknown",
            tags=tags,
            severity=severity,
            impact_score=impact,
        ))
    return tuple(items)


class NewsAggregator:
    """Fetch enabled RSS/Atom sources concurrently with isolated source failures."""

    def __init__(self, sources: tuple[NewsSource, ...], concurrency: int = 5) -> None:
        self.sources = tuple(source for source in sources if source.enabled)
        self.concurrency = max(1, min(concurrency, 10))

    async def fetch_all(self, client: httpx.AsyncClient | None = None) -> NewsFetchResult:
        owns_client = client is None
        http = client or httpx.AsyncClient(timeout=12, follow_redirects=True)
        semaphore = asyncio.Semaphore(self.concurrency)

        async def fetch_one(
            source: NewsSource,
        ) -> tuple[tuple[NewsItem, ...], str | None, NewsSourceResult]:
            async with semaphore:
                attempted_at = datetime.now(UTC)
                http_status: int | None = None
                try:
                    response = await http.get(
                        source.feed_url,
                        headers={"Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml"},
                    )
                    http_status = response.status_code
                    response.raise_for_status()
                    expected_host = urlsplit(source.feed_url).hostname
                    if response.url.host != expected_host:
                        raise ValueError("Cross-domain feed redirects are not allowed.")
                    source_items = parse_feed(response.content, source, fetched_at=attempted_at)
                    published = [item.published_at for item in source_items if item.published_at is not None]
                    health = NewsSourceResult(
                        source_id=source.source_id,
                        source_name=source.name,
                        source_type=source.source_type,
                        trust_tier=source.trust_tier,
                        status="healthy",
                        attempted_at=attempted_at,
                        http_status=http_status,
                        item_count=len(source_items),
                        latest_published_at=max(published) if published else None,
                        error_code=None,
                    )
                    return source_items, None, health
                except (httpx.HTTPError, ValueError) as exc:
                    logger.warning("News source %s failed (%s)", source.source_id, type(exc).__name__)
                    health = NewsSourceResult(
                        source_id=source.source_id,
                        source_name=source.name,
                        source_type=source.source_type,
                        trust_tier=source.trust_tier,
                        status="error",
                        attempted_at=attempted_at,
                        http_status=http_status,
                        item_count=0,
                        latest_published_at=None,
                        error_code=type(exc).__name__,
                    )
                    return (), f"{source.source_id}: {type(exc).__name__}", health

        try:
            results = await asyncio.gather(*(fetch_one(source) for source in self.sources))
        finally:
            if owns_client:
                await http.aclose()

        items = [item for batch, _, _ in results for item in batch]
        items.sort(key=lambda item: item.published_at or item.fetched_at, reverse=True)
        errors = tuple(error for _, error, _ in results if error)
        source_results = tuple(health for _, _, health in results)
        return NewsFetchResult(
            items=tuple(items), errors=errors, source_results=source_results
        )
