from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from bot.collector import send_news_alerts


class FakeStore:
    def __init__(self, items):
        self.items = items
        self.alerted = []

    async def get_unalerted_news_items(self, limit=20):
        return self.items[:limit]

    async def mark_news_item_alerted(self, item_id):
        self.alerted.append(item_id)


class FakeNotifier:
    enabled = True

    def __init__(self, result=True):
        self.send = AsyncMock(return_value=result)


def item(item_id, source_name):
    return SimpleNamespace(
        id=item_id,
        fingerprint="same-headline-fingerprint",
        severity="critical_review",
        source_name=source_name,
        url=f"https://{source_name.lower()}.example/incident",
        published_at=datetime(2026, 12, 17, tzinfo=UTC),
        impact_score=95,
        title="THORChain critical exploit",
        summary="Critical security incident reported.",
    )


@pytest.mark.asyncio
async def test_news_alerts_group_duplicate_headlines_and_mark_after_success():
    store = FakeStore([item(1, "THORChain Blog"), item(2, "CoinDesk")])
    notifier = FakeNotifier(True)
    sent = await send_news_alerts(store, notifier)
    assert sent == 1
    notifier.send.assert_awaited_once()
    message = notifier.send.await_args.args[0]
    assert "THORChain Blog, CoinDesk" in message
    assert "not a trading instruction" in message
    assert store.alerted == [1, 2]


@pytest.mark.asyncio
async def test_news_alerts_remain_pending_when_telegram_delivery_fails():
    store = FakeStore([item(1, "THORChain Blog")])
    notifier = FakeNotifier(False)
    sent = await send_news_alerts(store, notifier)
    assert sent == 0
    assert store.alerted == []


@pytest.mark.asyncio
async def test_news_alerts_are_skipped_when_telegram_is_not_configured():
    store = FakeStore([item(1, "THORChain Blog")])
    notifier = FakeNotifier(True)
    notifier.enabled = False
    sent = await send_news_alerts(store, notifier)
    assert sent == 0
    notifier.send.assert_not_awaited()
