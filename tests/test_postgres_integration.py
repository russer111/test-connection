import asyncio
import os
import subprocess
from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import select

import pytest

from bot.okx_spot_adapter import OKXSpotBTCUSDTAdapter, okx_l2_observation_to_storage_payload
from bot.storage import MarketStore, OKXSpotBookObservation


@pytest.mark.asyncio
async def test_postgres_market_store_integration():
    database_url = os.getenv("TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("TEST_DATABASE_URL is not configured")

    # Exercise the same explicit migration path used by the Compose deployment.
    subprocess.run(
        ["alembic", "upgrade", "head"],
        check=True,
        env={**os.environ, "DATABASE_URL": database_url},
    )
    store = MarketStore(database_url)
    await store.check_ready()
    candle = {
        "symbol": "BTCUSDT",
        "interval": "1d",
        "open_time": datetime(2026, 12, 16, tzinfo=UTC),
        "close_time": datetime(2026, 12, 16, 23, 59, tzinfo=UTC),
        "open": Decimal("64000"),
        "high": Decimal("66000"),
        "low": Decimal("63500"),
        "close": Decimal("65000"),
        "volume": Decimal("12.5"),
        "quote_volume": Decimal("800000"),
        "trades": 100,
        "source": "postgres-integration-test",
    }
    try:
        await store.save_btc_candles([candle])
        rows = await store.get_btc_candles()
        assert any(row.source == "postgres-integration-test" for row in rows)

        from bot.news import NewsSourceResult

        source_result = NewsSourceResult(
            source_id="postgres-news", source_name="Postgres News Test",
            source_type="analytics_research", trust_tier="editorial",
            status="healthy", attempted_at=datetime.now(UTC), http_status=200,
            item_count=3, latest_published_at=datetime.now(UTC), error_code=None,
        )
        assert await store.save_news_source_health([source_result]) == 1
        source_rows = await store.get_news_source_health()
        assert any(
            row.source_id == "postgres-news" and row.last_success_item_count == 3
            for row in source_rows
        )

        from bot.providers.hyperliquid import HyperliquidFill, HyperliquidFillHistory

        account = "0x" + "2" * 40
        observed_at = datetime.now(UTC).replace(microsecond=0)
        observed_ms = int(observed_at.timestamp() * 1000)
        fill = HyperliquidFill(
            venue="hyperliquid", account=account, event_id="postgres-test-fill-1",
            timestamp=observed_at, symbol="BTC", side="buy", direction="Open Long",
            quantity=Decimal("0.001"), price=Decimal("65000.123456789012345"),
            closed_pnl=Decimal("-0.12"), fee=Decimal("0.00001"),
            fee_token="USDC", transaction_hash="0xpostgres-test",
            raw_payload={"tid": "postgres-test-fill-1", "coin": "BTC"},
            source="hyperliquid_info_user_fills_by_time",
        )
        history = HyperliquidFillHistory(
            fills=(fill,), start_time_ms=observed_ms - 1000, end_time_ms=observed_ms + 1000,
            pages_fetched=1, pagination_complete=True, possible_truncation=False,
            api_history_limit=10000, history_cap_may_apply=True,
            history_cap_reached=False, source="userFillsByTime",
            stop_reason=None, estimated_request_weight=21, request_weight_budget=1000,
        )
        assert await store.save_hyperliquid_fill_history(account, history) == 1
        assert await store.save_hyperliquid_fill_history(account, history) == 0
        stored_fills = await store.get_hyperliquid_fills(account)
        assert len(stored_fills) == 1
        assert stored_fills[0].price == str(fill.price)
        assert stored_fills[0].ranking_eligible is False
        stored_ingestions = await store.get_hyperliquid_fill_ingestions(account)
        assert len(stored_ingestions) == 1
        assert stored_ingestions[0].pagination_complete is True

        from bot.providers.hyperliquid import (
            HyperliquidPortfolioHistory,
            HyperliquidPortfolioPoint,
            HyperliquidPortfolioWindow,
        )

        portfolio_history = HyperliquidPortfolioHistory(
            account=account, observed_at=observed_at,
            points=(
                HyperliquidPortfolioPoint(
                    window="allTime", metric="account_value", timestamp=observed_at,
                    value=Decimal("65000.123456789"), raw_payload={
                        "timestamp_ms": observed_ms, "value": "65000.123456789",
                    },
                ),
                HyperliquidPortfolioPoint(
                    window="allTime", metric="pnl", timestamp=observed_at,
                    value=Decimal("123.45"), raw_payload={
                        "timestamp_ms": observed_ms, "value": "123.45",
                    },
                ),
            ),
            windows=(HyperliquidPortfolioWindow(
                name="allTime", volume=Decimal("1000000"),
                raw_payload={
                    "accountValueHistory": [[observed_ms, "65000.123456789"]],
                    "pnlHistory": [[observed_ms, "123.45"]],
                    "vlm": "1000000",
                },
            ),),
            source="hyperliquid_info_portfolio",
            completeness="partial_until_transfers_funding_fills_and_equity_are_reconciled",
            ranking_eligible=False,
        )
        assert await store.save_hyperliquid_portfolio_history(portfolio_history) == 2
        stored_portfolio = await store.get_hyperliquid_portfolio_observations(
            account, window="allTime", metric="account_value"
        )
        assert len(stored_portfolio) == 1
        assert stored_portfolio[0].value == "65000.123456789"
        assert stored_portfolio[0].ranking_eligible is False
        stored_portfolio_ingestions = await store.get_hyperliquid_portfolio_ingestions(account)
        assert len(stored_portfolio_ingestions) == 1
        from bot.providers.hyperliquid import HyperliquidAccountFamily, HyperliquidSubAccount

        subaccount = "0x" + "3" * 40
        raw_subaccount = {
            "name": "pg-sub", "subAccountUser": subaccount, "master": account,
            "clearinghouseState": {}, "spotState": {},
        }
        family = HyperliquidAccountFamily(
            requested_account=account, role="user", master_account=account,
            members=(account, subaccount),
            subaccounts=(HyperliquidSubAccount(
                address=subaccount, master=account, name="pg-sub",
                clearinghouse_state={}, spot_state={}, raw_payload=raw_subaccount,
            ),),
            scope_verified=True, observed_at=observed_at,
            source="userRole+subAccounts",
            completeness="master_and_all_reported_subaccounts_observed",
            raw_role_payload={"role": "user"},
            raw_subaccounts_payload=(raw_subaccount,),
        )
        family_id = await store.save_hyperliquid_account_family(family)
        assert family_id > 0
        family_rows = await store.get_hyperliquid_account_family_snapshots(account)
        assert len(family_rows) == 1
        assert family_rows[0].scope_verified is True
        assert set(family_rows[0].members) == {account, subaccount}

        from bot.providers.hyperliquid import (
            HyperliquidUserVaultEquities,
            HyperliquidUserVaultPosition,
            HyperliquidVaultDetails,
            HyperliquidVaultDiscovery,
        )

        vault_address = "0x" + "4" * 40
        leader_address = "0x" + "5" * 40
        vault_raw = {"vaultAddress": vault_address, "equity": "321.987"}
        vault_position = HyperliquidUserVaultPosition(
            account=account, vault_address=vault_address,
            equity=Decimal("321.987"), observed_at=observed_at,
            raw_payload=vault_raw,
        )
        user_vault_equities = HyperliquidUserVaultEquities(
            account=account, positions=(vault_position,), observed_at=observed_at,
            source="hyperliquid_info_user_vault_equities",
            completeness="point_in_time_equity_snapshot_not_historical_return",
        )
        vault_details = HyperliquidVaultDetails(
            vault_address=vault_address, leader=leader_address,
            name="Postgres vault", description="", user=account,
            apr=Decimal("0.1"), leader_fraction=Decimal("0.05"),
            leader_commission=Decimal("0"), max_distributable=Decimal("500"),
            max_withdrawable=Decimal("400"), is_closed=False,
            allow_deposits=True, always_close_on_withdraw=False,
            follower_state={"vaultEquity": "321.987"},
            relationship=None, portfolio=(), followers=(),
            observed_at=observed_at,
            raw_payload={
                "name": "Postgres vault", "vaultAddress": vault_address,
                "leader": leader_address, "followers": [],
            },
        )
        vault_discovery = HyperliquidVaultDiscovery(
            account=account, equities=user_vault_equities,
            details=(vault_details,), details_complete=True,
            stop_reason=None, observed_at=observed_at,
        )
        vault_save = await store.save_hyperliquid_vault_discovery(vault_discovery)
        assert vault_save["equity_snapshots"] == 1
        assert vault_save["vault_detail_snapshots"] == 1
        vault_equity_rows = await store.get_hyperliquid_user_vault_equity_snapshots(account)
        assert len(vault_equity_rows) == 1
        assert vault_equity_rows[0].equity == "321.987"
        vault_detail_rows = await store.get_hyperliquid_vault_details_snapshots(vault_address, user=account)
        assert len(vault_detail_rows) == 1
        assert vault_detail_rows[0].leader == leader_address
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_postgres_okx_l2_adapter_persistence_replay_conflict_and_race():
    database_url = os.getenv("TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("TEST_DATABASE_URL is not configured")

    subprocess.run(
        ["alembic", "upgrade", "head"],
        check=True,
        env={**os.environ, "DATABASE_URL": database_url},
    )
    store = MarketStore(database_url)
    await store.check_ready()
    now = datetime.now(UTC)
    sequence_id = str(int(uuid4().hex, 16))
    adapter = OKXSpotBTCUSDTAdapter()
    typed = adapter.apply_book_message(
        {
            "arg": {"channel": "books", "instId": "BTC-USDT"},
            "action": "snapshot",
            "data": [{
                "ts": str(int((now.timestamp() - 0.1) * 1000)),
                "seqId": int(sequence_id),
                "prevSeqId": -1,
                "bids": [["65000.0", "0.5"], ["64999.0", "1.25"]],
                "asks": [["65001.0", "0.4"], ["65002.0", "1.5"]],
                "checksum": 0,
            }],
        },
        received_at=now,
    )
    assert typed is not None
    payload = okx_l2_observation_to_storage_payload(typed)
    try:
        async def persist():
            return await store.save_okx_order_book_observation(payload)

        # Two independent database sessions race on the same unique sequence.
        first_id, replay_id = await asyncio.gather(persist(), persist())
        assert first_id == replay_id
        assert await store.save_okx_order_book_observation(payload) == first_id

        async with store.sessions() as session:
            row = await session.scalar(
                select(OKXSpotBookObservation).where(
                    OKXSpotBookObservation.provider_id == "okx",
                    OKXSpotBookObservation.instrument == "BTC-USDT",
                    OKXSpotBookObservation.sequence_id == sequence_id,
                )
            )
        assert row is not None
        assert row.id == first_id
        assert row.source_id == "okx_spot_l2"
        assert row.endpoint == "/ws/v5/public#books"
        assert row.raw_payload_sha256 == typed.raw_payload_sha256
        assert row.observation_payload["upstream_ids"] == ["okx.com"]

        conflict = {**payload, "raw_payload_sha256": "f" * 64}
        with pytest.raises(ValueError, match="Conflicting OKX L2"):
            await store.save_okx_order_book_observation(conflict)

        # Race two different payloads for a fresh sequence. Exactly one may win;
        # the losing unique-key insert must surface the same domain conflict,
        # not leak a backend-specific IntegrityError.
        race_sequence_id = str(int(uuid4().hex, 16))
        race_payload_a = {**payload, "sequence_id": race_sequence_id}
        race_payload_b = {
            **race_payload_a,
            "raw_payload_sha256": "e" * 64,
        }
        barrier = asyncio.Barrier(2)

        async def persist_conflicting(candidate):
            await barrier.wait()
            return await store.save_okx_order_book_observation(candidate)

        outcomes = await asyncio.gather(
            persist_conflicting(race_payload_a),
            persist_conflicting(race_payload_b),
            return_exceptions=True,
        )
        successes = [item for item in outcomes if isinstance(item, int)]
        failures = [item for item in outcomes if isinstance(item, Exception)]
        assert len(successes) == 1, outcomes
        assert len(failures) == 1, outcomes
        assert isinstance(failures[0], ValueError), outcomes
        assert "Conflicting OKX L2" in str(failures[0])

        async with store.sessions() as session:
            raced_row = await session.scalar(
                select(OKXSpotBookObservation).where(
                    OKXSpotBookObservation.provider_id == "okx",
                    OKXSpotBookObservation.instrument == "BTC-USDT",
                    OKXSpotBookObservation.sequence_id == race_sequence_id,
                )
            )
        assert raced_row is not None
        assert raced_row.raw_payload_sha256 in {
            race_payload_a["raw_payload_sha256"],
            race_payload_b["raw_payload_sha256"],
        }
    finally:
        await store.close()
