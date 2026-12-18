from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest

from bot.news import NewsAggregator, NewsSource, canonicalize_url, load_news_sources, parse_feed


RSS = b"""<?xml version="1.0"?>
<rss version="2.0"><channel><item>
<title>THORChain pauses swaps after critical vulnerability</title>
<link>https://example.com/security?utm_source=rss</link>
<pubDate>Wed, 17 Dec 2026 10:00:00 GMT</pubDate>
<description><![CDATA[<p>Security breach and exploit response.</p><script>ignore()</script>]]></description>
</item><item>
<title>THORChain pauses swaps after critical vulnerability</title>
<link>https://example.com/security?utm_source=duplicate</link>
<pubDate>Wed, 17 Dec 2026 10:00:00 GMT</pubDate>
</item></channel></rss>"""


ATOM = b"""<?xml version="1.0"?>
<feed xmlns="http://www.w3.org/2005/Atom"><entry>
<title>Bitcoin Core release notes</title>
<link href="https://example.org/release#top" rel="alternate"/>
<updated>2026-12-17T09:00:00Z</updated>
<summary>New Bitcoin software release.</summary>
</entry></feed>"""


def source(source_id="thor", url="https://example.com/feed.xml"):
    return NewsSource(source_id, "Example", url, "protocol_primary", "primary")


def test_canonicalize_url_removes_tracking_and_fragment():
    assert canonicalize_url("HTTPS://Example.com/a/?utm_source=x&b=2#top") == (
        "https://example.com/a?b=2"
    )
    assert canonicalize_url("file:///etc/passwd") == ""


def test_parse_rss_deduplicates_and_marks_security_item_critical():
    items = parse_feed(RSS, source(), datetime(2026, 12, 17, tzinfo=UTC))
    assert len(items) == 1
    item = items[0]
    assert item.url == "https://example.com/security"
    assert item.severity == "critical_review"
    assert item.impact_score == 95
    assert "THORCHAIN" in item.tags
    assert "SECURITY" in item.tags
    assert "ignore()" not in item.summary
    assert item.timestamp_quality == "publisher_timestamp"


def test_parse_atom_feed_and_preserve_utc_timestamp():
    items = parse_feed(ATOM, source("btc"), datetime(2026, 12, 17, tzinfo=UTC))
    assert len(items) == 1
    assert items[0].title == "Bitcoin Core release notes"
    assert items[0].url == "https://example.org/release"
    assert items[0].published_at == datetime(2026, 12, 17, 9, tzinfo=UTC)


def test_invalid_xml_oversized_feed_and_dtd_are_rejected():
    with pytest.raises(ValueError, match="valid RSS/Atom XML"):
        parse_feed(b"<not-xml", source())
    with pytest.raises(ValueError, match="3 MB"):
        parse_feed(b"x" * 3_000_001, source())
    with pytest.raises(ValueError, match="DTD"):
        parse_feed(b'<!DOCTYPE feed [<!ENTITY x "boom">]><rss/>', source())


def test_load_news_source_registry():
    path = Path(__file__).parents[1] / "config" / "news_sources.yaml"
    sources = load_news_sources(path)
    assert len(sources) >= 11
    by_id = {item.source_id: item for item in sources}
    assert by_id["thorchain_blog"].trust_tier == "primary"
    assert by_id["defillama_research"].enabled is True
    assert by_id["coinmetrics_sotn"].enabled is True
    assert by_id["sec_press_releases"].enabled is False
    assert by_id["cftc_press_releases"].enabled is False


@pytest.mark.asyncio
async def test_aggregator_isolates_failed_sources_and_keeps_good_items():
    def handler(request):
        if request.url.host == "bad.example":
            return httpx.Response(503)
        return httpx.Response(200, content=RSS)

    transport = httpx.MockTransport(handler)
    aggregator = NewsAggregator((source("good", "https://good.example/feed"), source("bad", "https://bad.example/feed")))
    async with httpx.AsyncClient(transport=transport) as client:
        result = await aggregator.fetch_all(client)
    assert len(result.items) == 1
    assert result.errors == ("bad: HTTPStatusError",)
    health = {item.source_id: item for item in result.source_results}
    assert health["good"].status == "healthy"
    assert health["good"].http_status == 200
    assert health["good"].item_count == 1
    assert health["good"].error_code is None
    assert health["bad"].status == "error"
    assert health["bad"].http_status == 503
    assert health["bad"].item_count == 0
    assert health["bad"].error_code == "HTTPStatusError"
    assert health["good"].attempted_at.tzinfo is not None



@pytest.mark.asyncio
async def test_aggregator_rejects_cross_domain_redirects():
    def handler(request):
        if request.url.host == "public.example":
            return httpx.Response(302, headers={"Location": "https://internal.example/secret"})
        return httpx.Response(200, content=RSS)

    transport = httpx.MockTransport(handler)
    aggregator = NewsAggregator((source("redirect", "https://public.example/feed"),))
    async with httpx.AsyncClient(transport=transport, follow_redirects=True) as client:
        result = await aggregator.fetch_all(client)
    assert result.items == ()
    assert result.errors == ("redirect: ValueError",)
    assert result.source_results[0].status == "error"
    assert result.source_results[0].http_status == 200
    assert result.source_results[0].error_code == "ValueError"



def test_short_ticker_tags_use_word_boundaries():
    from bot.news import _triage

    tags, severity, _ = _triage("The author published an article", "")
    assert "THORCHAIN" not in tags
    assert severity == "routine"
