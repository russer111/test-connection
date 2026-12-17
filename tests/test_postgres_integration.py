import os
import subprocess
from datetime import UTC, datetime
from decimal import Decimal

import pytest

from bot.storage import MarketStore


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
    finally:
        await store.close()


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