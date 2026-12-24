import asyncio
import hashlib
import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient

from bot.api import (
    _btc_data_quality,
    _protection_source_state,
    _public_portfolio_summary,
    _redact_protection_payload,
    create_app,
)
from bot.okx_spot_adapter import OKXSpotBTCUSDTAdapter
from bot.okx_spot_evidence_collector import run_okx_spot_evidence_collector
from bot.paper_observer import start_paper_run
from bot.storage import MarketStore
from bot.providers.okx_copytrading import OKXLeadTrader, OKXLeaderboardPage


class FakeThorchainClient:
    async def get_pools(self, status: str = "available") -> list[dict[str, str]]:
        return [{
            "asset": "BTC.BTC",
            "status": status,
            "assetDepth": "123456",
            "runeDepth": "789012",
            "assetPriceUSD": "65000",
            "liquidityInUSD": "1000000",
            "volume24h": "250000",
        }]

    async def get_pool_depth_history(self, pool: str, interval: str = "day", count: int = 90):
        return {"intervals": [{
            "startTime": "1797379200000",
            "endTime": "1797465600000",
            "assetDepth": "123456",
            "runeDepth": "789012",
            "assetPriceUSD": "65000",
        }]}


class FakeBTCClient:
    async def get_order_book(self, symbol="BTCUSDT", limit=1000):
        return {
            "lastUpdateId": 1,
            "bids": [["99", "100"], ["98.5", "80"], ["97", "200"]],
            "asks": [["101", "90"], ["101.5", "70"], ["103", "180"]],
        }

    async def get_klines(self, symbol: str = "BTCUSDT", interval: str = "1d", limit: int = 365):
        # Keep the fixture fresh relative to the runtime clock; a fixed historical
        # date eventually crosses the production staleness threshold and flakes CI.
        candle_open = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=1)
        candle_close = candle_open + timedelta(days=1) - timedelta(minutes=1)
        return [{
            "symbol": symbol,
            "interval": interval,
            "open_time": candle_open,
            "close_time": candle_close,
            "open": Decimal("64000"),
            "high": Decimal("66000"),
            "low": Decimal("63500"),
            "close": Decimal("65000"),
            "volume": Decimal("123.45"),
            "quote_volume": Decimal("8000000"),
            "trades": 1234,
            "source": "binance_spot_public",
        }]



class FakeMarketCatalogClient:
    async def get_top_assets(self, *, per_page=100, page=1):
        return {
            "data": [{
                "id": "bitcoin", "symbol": "BTC", "name": "Bitcoin",
                "current_price": 65000, "market_cap": 1_000_000,
                "market_cap_rank": 1, "total_volume": 1000,
                "price_change_percentage_24h": 2.5,
            }][:per_page],
            "source": "CoinGecko public API", "status": "fresh",
            "stale": False, "age_seconds": 0, "observed_at": datetime.now(UTC).isoformat(),
        }

    async def search_assets(self, query, *, limit=10):
        return {
            "data": [{
                "id": "ethereum", "symbol": "ETH", "name": "Ethereum",
                "current_price": 3000, "market_cap_rank": 2,
            }][:limit] if query.lower() in {"eth", "ethereum"} else [],
            "source": "CoinGecko public API search", "status": "fresh",
            "stale": False, "age_seconds": 0, "observed_at": datetime.now(UTC).isoformat(),
        }

class FakeDexSearchClient:
    async def search_pairs(self, query, *, limit=20):
        rows = [{
            "id": "dex:solana:mint-pepe",
            "symbol": "PEPE",
            "name": "Pepe",
            "current_price": 0.00001,
            "market_cap": 500000,
            "market_cap_rank": None,
            "total_volume": 10000,
            "price_change_percentage_1h": 1.0,
            "price_change_percentage_24h": 5.0,
            "price_change_percentage_7d": None,
            "chain_id": "solana",
            "dex_id": "raydium",
            "token_address": "mint-pepe",
            "pair_address": "pair-pepe",
            "pair_url": "https://dexscreener.com/solana/pair-pepe",
            "liquidity_usd": 25000,
            "source": "DEX Screener",
        }, {
            "id": "dex:solana:mint-pepe",
            "symbol": "PEPE",
            "name": "Pepe",
            "current_price": 0.000011,
            "market_cap": 500000,
            "market_cap_rank": None,
            "total_volume": 12000,
            "price_change_percentage_1h": 1.2,
            "price_change_percentage_24h": 5.2,
            "price_change_percentage_7d": None,
            "chain_id": "solana",
            "dex_id": "orca",
            "token_address": "mint-pepe",
            "pair_address": "pair-pepe-orca",
            "pair_url": "https://dexscreener.com/solana/pair-pepe-orca",
            "liquidity_usd": 40000,
            "source": "DEX Screener",
        }] if query.lower() in {"pepe", "pepe token"} else []
        return {
            "data": rows[:limit], "source": "DEX Screener", "status": "fresh",
            "stale": False, "age_seconds": 0, "observed_at": datetime.now(UTC).isoformat(),
        }


class FakeOKXCopyTradingClient:
    def __init__(self):
        self.profile_calls = 0
        self.leaderboard_calls = 0
        self.fail_profiles = False
        self.fail_leaderboard = False

    async def get_trader_profile(self, unique_code, **kwargs):
        self.profile_calls += 1
        if self.fail_profiles:
            raise ValueError("simulated upstream outage")
        return {
            "venue": "okx",
            "unique_code": unique_code,
            "inst_type": kwargs.get("inst_type", "SWAP"),
            "observed_at": datetime(2026, 12, 17, tzinfo=UTC).isoformat(),
            "source": "okx_public_copytrading_profile",
            "trust_tier": "B",
            "ranking_eligible": False,
            "daily_pnl_observations": [{"begin_ts": 1701100800000, "cumulative_pnl_ratio": "0.12"}],
            "current_positions": [{"instId": "BTC-USDT-SWAP", "lever": "2"}],
            "closed_positions_last_three_months": [],
            "coverage": {"complete_lifetime_equity_curve": False},
        }

    async def get_leaderboard(self, **kwargs):
        self.leaderboard_calls += 1
        if self.fail_leaderboard:
            raise ValueError("simulated upstream outage")
        return OKXLeaderboardPage(
            traders=(OKXLeadTrader(
                venue="okx",
                unique_code="ABCDEF0123456789",
                nickname="Test trader",
                aum=Decimal("10000"),
                pnl_90d=Decimal("1500"),
                pnl_ratio_90d=Decimal("0.15"),
                win_ratio=Decimal("0.62"),
                lead_days=180,
                copy_trader_count=25,
                instruments=("BTC-USDT-SWAP",),
                profile_image_url=None,
                data_version="20261217120000",
                observed_at=datetime(2026, 12, 17, tzinfo=UTC),
            ),),
            page=kwargs.get("page", 1),
            total_pages=3,
            data_version="20261217120000",
        )


def make_client(okx_client=None, store=None, market_catalog_client=None, dex_search_client=None):
    app = create_app(
        FakeThorchainClient(),
        FakeBTCClient(),
        store or MarketStore("sqlite+aiosqlite:///:memory:"),
        okx_client or FakeOKXCopyTradingClient(),
        market_catalog_client or FakeMarketCatalogClient(),
        dex_search_client or FakeDexSearchClient(),
    )
    return TestClient(app)



def test_market_trade_flow_endpoints_return_read_only_cvd_and_quality():
    class FakeTradeStore(MarketStore):
        async def get_aggregate_trades(self, symbol, *, start=None, limit=5000):
            now = datetime.now(UTC)
            return [
                SimpleNamespace(
                    aggregate_trade_id=100,
                    price=Decimal("100"),
                    quantity=Decimal("2"),
                    quote_quantity=Decimal("200"),
                    aggressor_side="buy",
                    trade_time=now - timedelta(seconds=2),
                    event_time=now - timedelta(seconds=2),
                ),
                SimpleNamespace(
                    aggregate_trade_id=101,
                    price=Decimal("99"),
                    quantity=Decimal("1"),
                    quote_quantity=Decimal("99"),
                    aggressor_side="sell",
                    trade_time=now - timedelta(seconds=1),
                    event_time=now - timedelta(seconds=1),
                ),
            ][:limit]

        async def get_service_heartbeat(self, service_name):
            return SimpleNamespace(status="healthy", last_heartbeat_at=datetime.now(UTC))

        async def get_latest_order_book_sample(self, symbol):
            return None

    with make_client(store=FakeTradeStore("sqlite+aiosqlite:///:memory:")) as client:
        flow = client.get("/v1/market/trade-flow/BTCUSDT")
        trades = client.get("/v1/market/trades/BTCUSDT")
    assert flow.status_code == 200
    body = flow.json()
    assert body["cvd_quote"] == "101"
    assert body["buy_aggressor_quote_volume"] == "200"
    assert body["sell_aggressor_quote_volume"] == "99"
    assert body["coverage"] == "contiguous_in_sample"
    assert body["freshness"] == "fresh"
    assert body["collector_heartbeat"] == "healthy"
    assert body["orderbook_context"]["status"] == "unknown"
    assert trades.status_code == 200
    assert [row["aggregate_trade_id"] for row in trades.json()["data"]] == [100, 101]


def test_market_trade_flow_fails_closed_when_collector_heartbeat_is_degraded():
    class DegradedTradeStore(MarketStore):
        async def get_aggregate_trades(self, symbol, *, start=None, limit=5000):
            now = datetime.now(UTC)
            return [SimpleNamespace(
                aggregate_trade_id=301, price=Decimal("100"), quantity=Decimal("1"),
                quote_quantity=Decimal("100"), aggressor_side="buy",
                trade_time=now - timedelta(seconds=1), event_time=now - timedelta(seconds=1),
            )]

        async def get_service_heartbeat(self, service_name):
            return SimpleNamespace(status="degraded", last_heartbeat_at=datetime.now(UTC))

        async def get_latest_order_book_sample(self, symbol):
            return None

    with make_client(store=DegradedTradeStore("sqlite+aiosqlite:///:memory:")) as client:
        body = client.get("/v1/market/trade-flow/BTCUSDT").json()
    assert body["trade_freshness"] == "fresh"
    assert body["freshness"] == "degraded"
    assert body["collector_heartbeat"] == "degraded"


def test_market_trade_flow_preserves_fractional_trade_age_at_staleness_boundary():
    class FractionalStaleTradeStore(MarketStore):
        async def get_aggregate_trades(self, symbol, *, start=None, limit=5000):
            now = datetime.now(UTC)
            return [SimpleNamespace(
                aggregate_trade_id=400,
                price=Decimal("100"),
                quantity=Decimal("1"),
                quote_quantity=Decimal("100"),
                aggressor_side="buy",
                trade_time=now - timedelta(seconds=30.9),
                event_time=now - timedelta(seconds=30.9),
            )]

        async def get_service_heartbeat(self, service_name):
            return SimpleNamespace(status="healthy", last_heartbeat_at=datetime.now(UTC))

        async def get_latest_order_book_sample(self, symbol):
            return None

    with make_client(store=FractionalStaleTradeStore("sqlite+aiosqlite:///:memory:")) as client:
        body = client.get("/v1/market/trade-flow/BTCUSDT").json()

    assert body["age_seconds"] > 30
    assert body["trade_freshness"] == "stale"
    assert body["freshness"] == "stale"


def test_market_trade_flow_marks_old_collector_heartbeat_stale():
    class StaleTradeStore(MarketStore):
        async def get_aggregate_trades(self, symbol, *, start=None, limit=5000):
            now = datetime.now(UTC)
            return [SimpleNamespace(
                aggregate_trade_id=401, price=Decimal("100"), quantity=Decimal("1"),
                quote_quantity=Decimal("100"), aggressor_side="buy",
                trade_time=now - timedelta(seconds=1), event_time=now - timedelta(seconds=1),
            )]

        async def get_service_heartbeat(self, service_name):
            return SimpleNamespace(
                status="healthy",
                last_heartbeat_at=datetime.now(UTC) - timedelta(seconds=31),
            )

        async def get_latest_order_book_sample(self, symbol):
            return None

    with make_client(store=StaleTradeStore("sqlite+aiosqlite:///:memory:")) as client:
        body = client.get("/v1/market/trade-flow/BTCUSDT").json()
    assert body["trade_freshness"] == "fresh"
    assert body["freshness"] == "stale"
    assert body["heartbeat_age_seconds"] >= 31


def test_market_trade_flow_marks_id_gaps_and_rejects_bad_symbols():
    class FakeTradeStore(MarketStore):
        async def get_aggregate_trades(self, symbol, *, start=None, limit=5000):
            now = datetime.now(UTC)
            return [
                SimpleNamespace(
                    aggregate_trade_id=200,
                    price=Decimal("1"),
                    quantity=Decimal("1"),
                    quote_quantity=Decimal("1"),
                    aggressor_side="buy",
                    trade_time=now,
                    event_time=now,
                ),
                SimpleNamespace(
                    aggregate_trade_id=202,
                    price=Decimal("1"),
                    quantity=Decimal("1"),
                    quote_quantity=Decimal("1"),
                    aggressor_side="sell",
                    trade_time=now,
                    event_time=now,
                ),
            ]

        async def get_service_heartbeat(self, service_name):
            return None

        async def get_latest_order_book_sample(self, symbol):
            return None

    with make_client(store=FakeTradeStore("sqlite+aiosqlite:///:memory:")) as client:
        gap = client.get("/v1/market/trade-flow/BTCUSDT")
        invalid = client.get("/v1/market/trade-flow/BTC-USDT")
    assert gap.status_code == 200
    assert gap.json()["coverage"] == "incomplete"
    assert gap.json()["gap_count"] == 1
    assert invalid.status_code == 400


def test_orderbook_history_endpoint_marks_limited_results_as_truncated():
    class FakeOrderBookHistoryStore(MarketStore):
        async def get_order_book_samples(self, symbol, hours=24, limit=5000, window_start=None):
            if limit != 2:
                return []
            now = datetime.now(UTC)
            return [
                SimpleNamespace(
                    observed_at=now - timedelta(seconds=15),
                    last_update_id=100,
                    data_status="sequence_synchronised",
                    payload={"spread_bps": 2.0, "depth_quote": {}, "visible_large_orders": []},
                ),
                SimpleNamespace(
                    observed_at=now,
                    last_update_id=101,
                    data_status="sequence_synchronised",
                    payload={"spread_bps": 2.1, "depth_quote": {}, "visible_large_orders": []},
                ),
            ]

    with make_client(store=FakeOrderBookHistoryStore("sqlite+aiosqlite:///:memory:")) as client:
        response = client.get("/v1/market/orderbook/BTCUSDT/history?limit=1")
    assert response.status_code == 200
    body = response.json()
    assert body["count"] == 1
    assert body["limit"] == 1
    assert body["truncated"] is True
    assert body["next_before"] == body["data"][0]["observed_at"]
    assert len(body["data"]) == 1


def test_orderbook_history_cursor_paginates_without_duplicates_or_gaps():
    class CursorOrderBookHistoryStore(MarketStore):
        async def get_order_book_samples(self, symbol, hours=24, limit=5000, before=None, window_start=None):
            if limit != 3:
                return []
            now = datetime.now(UTC)
            samples = [
                SimpleNamespace(
                    observed_at=now - timedelta(minutes=3),
                    last_update_id=100,
                    data_status="sequence_synchronised",
                    payload={"spread_bps": 2.0, "depth_quote": {}, "visible_large_orders": []},
                ),
                SimpleNamespace(
                    observed_at=now - timedelta(minutes=2),
                    last_update_id=101,
                    data_status="sequence_synchronised",
                    payload={"spread_bps": 2.1, "depth_quote": {}, "visible_large_orders": []},
                ),
                SimpleNamespace(
                    observed_at=now - timedelta(minutes=1),
                    last_update_id=102,
                    data_status="sequence_synchronised",
                    payload={"spread_bps": 2.2, "depth_quote": {}, "visible_large_orders": []},
                ),
            ]
            return [row for row in samples if before is None or row.observed_at < before]

    with make_client(store=CursorOrderBookHistoryStore("sqlite+aiosqlite:///:memory:")) as client:
        first = client.get("/v1/market/orderbook/BTCUSDT/history?limit=2")
        assert first.status_code == 200
        first_body = first.json()
        assert first_body["window_start"]
        assert [row["last_update_id"] for row in first_body["data"]] == [101, 102]
        assert first_body["truncated"] is True
        cursor = first_body["next_before"]
        assert cursor == first_body["data"][0]["observed_at"]

        second = client.get(
            "/v1/market/orderbook/BTCUSDT/history",
            params={"limit": 2, "before": cursor, "window_start": first_body["window_start"]},
        )
        assert second.status_code == 200
        second_body = second.json()
        assert [row["last_update_id"] for row in second_body["data"]] == [100]
        assert second_body["truncated"] is False
        assert second_body["next_before"] is None
        assert set(row["last_update_id"] for row in first_body["data"]).isdisjoint(
            row["last_update_id"] for row in second_body["data"]
        )


def test_orderbook_history_rejects_naive_cursor_timestamp():
    with make_client() as client:
        response = client.get(
            "/v1/market/orderbook/BTCUSDT/history?before=2026-12-18T12:00:00"
        )
    assert response.status_code == 422


def test_market_flow_analytics_endpoint_returns_point_in_time_buckets():
    requested_book_history = []

    class FakeFlowStore(MarketStore):
        async def get_aggregate_trades(self, symbol, *, start=None, limit=5000):
            now = datetime.now(UTC)

            def trade_row(trade_id, price, side, age_seconds):
                ingested_at = now
                payload_hash = hashlib.sha256(f"trade:{trade_id}".encode()).hexdigest()
                identity = {
                    "source_id": "binance_spot_aggtrade",
                    "provider": "binance",
                    "market_type": "spot",
                    "endpoint_id": "binance_spot_ws_aggtrade",
                    "upstream_roots": ["binance.com"],
                    "ingested_at": ingested_at.isoformat(),
                    "payload_hash": payload_hash,
                }
                provenance_hash = hashlib.sha256(json.dumps(
                    identity, sort_keys=True, separators=(",", ":"),
                    ensure_ascii=False, allow_nan=False,
                ).encode()).hexdigest()
                return SimpleNamespace(
                    symbol=symbol,
                    aggregate_trade_id=trade_id, price=Decimal(price), quantity=Decimal("1"),
                    quote_quantity=Decimal(price), aggressor_side=side,
                    trade_time=now - timedelta(seconds=age_seconds),
                    event_time=now - timedelta(seconds=age_seconds),
                    source="binance_spot_aggtrade",
                    source_id="binance_spot_aggtrade", provider="binance",
                    market_type="spot", endpoint_id="binance_spot_ws_aggtrade",
                    upstream_roots=["binance.com"], ingested_at=ingested_at,
                    payload_hash=payload_hash, provenance_hash=provenance_hash,
                )

            return [
                trade_row(501, "100", "buy", 20),
                trade_row(502, "101", "sell", 10),
            ][:limit]

        async def get_service_heartbeat(self, service_name):
            return SimpleNamespace(status="healthy", last_heartbeat_at=datetime.now(UTC))

        async def get_order_book_samples(self, symbol, hours=24, limit=5000):
            requested_book_history.append((symbol, hours, limit))
            now = datetime.now(UTC)
            observed_at = now - timedelta(seconds=10)
            levels = {
                "spread_bps": 2.0,
                "depth_imbalance": 0.1,
                "best_bid": "59999",
                "best_ask": "60001",
                "quote_currency": "USDT",
                "bids": [["59999", "1"]],
                "asks": [["60001", "1"]],
                "last_exchange_event_time_ms": int(observed_at.timestamp() * 1000),
            }
            payload_hash = hashlib.sha256(json.dumps(
                levels, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False,
            ).encode()).hexdigest()
            provenance = {
                "schema_version": 1,
                "source_id": "binance_spot_l2",
                "provider": "binance",
                "venue": "binance",
                "market_type": "spot",
                "instrument": "BTCUSDT",
                "quote_currency": "USDT",
                "endpoint_id": "binance_spot_ws_diff_depth+rest_depth_snapshot",
                "upstream_roots": ["binance.com"],
                "observed_at": observed_at.isoformat(),
                "received_at": now.isoformat(),
                "sequence_id": "12345",
                "payload_sha256": payload_hash,
            }
            provenance["provenance_sha256"] = hashlib.sha256(json.dumps(
                provenance, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False,
            ).encode()).hexdigest()
            levels["evidence_provenance"] = provenance
            return [SimpleNamespace(
                observed_at=observed_at,
                data_status="sequence_synchronised",
                last_update_id=12345,
                payload=levels,
            )]

    with make_client(store=FakeFlowStore("sqlite+aiosqlite:///:memory:")) as client:
        response = client.get("/v1/market/flow-analytics/BTCUSDT")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    body = response.json()["data"]
    assert body["algorithm_version"] == "flow-liquidity-v2"
    assert body["trade_coverage"] == "contiguous_in_sample"
    assert body["cvd_quote"] == "-1"
    assert body["live_execution_enabled"] is False
    assert body["source_health"]["aggregate_trades"]["status"] == "fresh"
    assert body["source_health"]["aggregate_trades"]["coverage"] == "contiguous_in_sample"
    assert body["source_health"]["orderbook"]["status"] == "healthy"
    assert body["source_health"]["orderbook"]["sample"]["last_update_id"] == 12345
    assert body["source_health"]["orderbook"]["sample"]["best_bid"] == "59999"
    assert body["source_health"]["orderbook"]["sample"]["best_ask"] == "60001"
    assert requested_book_history == [("BTCUSDT", 2, 500)]
    assert any(bucket["orderbook_context"]["status"] == "fresh" for bucket in body["data"])


def test_market_flow_analytics_exposes_degraded_trade_and_unknown_book_health():
    class DegradedFlowStore(MarketStore):
        async def get_aggregate_trades(self, symbol, *, start=None, limit=5000):
            now = datetime.now(UTC)
            return [SimpleNamespace(
                aggregate_trade_id=801, price=Decimal("100"), quantity=Decimal("1"),
                quote_quantity=Decimal("100"), aggressor_side="buy",
                trade_time=now - timedelta(seconds=1), event_time=now - timedelta(seconds=1),
            )]

        async def get_service_heartbeat(self, service_name):
            if service_name == "aggtrade_btcusdt":
                return SimpleNamespace(status="degraded", last_heartbeat_at=datetime.now(UTC))
            return None

        async def get_order_book_samples(self, symbol, hours=24, limit=5000):
            return []

    with make_client(store=DegradedFlowStore("sqlite+aiosqlite:///:memory:")) as client:
        response = client.get("/v1/market/flow-analytics/BTCUSDT")
    assert response.status_code == 200
    health = response.json()["data"]["source_health"]
    assert health["aggregate_trades"]["status"] == "degraded"
    assert health["aggregate_trades"]["trade_freshness"] == "fresh"
    assert health["orderbook"]["status"] == "unknown"


def test_market_flow_analytics_preserves_degraded_heartbeat_when_no_trades_exist():
    class EmptyDegradedFlowStore(MarketStore):
        async def get_aggregate_trades(self, symbol, *, start=None, limit=5000):
            return []

        async def get_service_heartbeat(self, service_name):
            if service_name == "aggtrade_btcusdt":
                return SimpleNamespace(status="degraded", last_heartbeat_at=datetime.now(UTC))
            return None

        async def get_order_book_samples(self, symbol, hours=24, limit=5000):
            return []

    with make_client(store=EmptyDegradedFlowStore("sqlite+aiosqlite:///:memory:")) as client:
        response = client.get("/v1/market/flow-analytics/BTCUSDT")
    assert response.status_code == 200
    health = response.json()["data"]["source_health"]
    assert health["aggregate_trades"]["coverage"] == "unknown"
    assert health["aggregate_trades"]["status"] == "degraded"


def test_market_flow_analytics_does_not_report_fresh_when_trade_history_is_truncated():
    class TruncatedHealthyFlowStore(MarketStore):
        async def get_aggregate_trades(self, symbol, *, start=None, limit=5000):
            now = datetime.now(UTC)
            return [SimpleNamespace(
                aggregate_trade_id=901, price=Decimal("100"), quantity=Decimal("1"),
                quote_quantity=Decimal("100"), aggressor_side="buy",
                trade_time=now - timedelta(seconds=1), event_time=now - timedelta(seconds=1),
            )][:limit]

        async def get_service_heartbeat(self, service_name):
            return SimpleNamespace(status="healthy", last_heartbeat_at=datetime.now(UTC))

        async def get_order_book_samples(self, symbol, hours=24, limit=5000):
            return []

    with make_client(store=TruncatedHealthyFlowStore("sqlite+aiosqlite:///:memory:")) as client:
        response = client.get("/v1/market/flow-analytics/BTCUSDT?limit=1")
    assert response.status_code == 200
    health = response.json()["data"]["source_health"]
    assert health["aggregate_trades"]["coverage"] == "incomplete"
    assert health["aggregate_trades"]["status"] == "degraded"


def test_market_flow_analytics_marks_limit_sized_history_as_truncated():
    class LimitedFlowStore(MarketStore):
        async def get_aggregate_trades(self, symbol, *, start=None, limit=5000):
            now = datetime.now(UTC)
            return [SimpleNamespace(
                aggregate_trade_id=501,
                price=Decimal("100"),
                quantity=Decimal("1"),
                quote_quantity=Decimal("100"),
                aggressor_side="buy",
                trade_time=now - timedelta(seconds=10),
                event_time=now - timedelta(seconds=10),
            )][:limit]

        async def get_order_book_samples(self, symbol, hours=24, limit=5000):
            return []

    with make_client(store=LimitedFlowStore("sqlite+aiosqlite:///:memory:")) as client:
        response = client.get("/v1/market/flow-analytics/BTCUSDT?limit=1")
    assert response.status_code == 200
    analytics = response.json()["data"]
    assert analytics["trade_count"] == 1
    assert analytics["trades_truncated"] is True
    assert analytics["trade_coverage"] == "incomplete"


def test_market_flow_analytics_empty_history_has_unknown_coverage():
    class EmptyFlowStore(MarketStore):
        async def get_aggregate_trades(self, symbol, *, start=None, limit=5000):
            return []

        async def get_order_book_samples(self, symbol, hours=24, limit=5000):
            return []

    with make_client(store=EmptyFlowStore("sqlite+aiosqlite:///:memory:")) as client:
        response = client.get("/v1/market/flow-analytics/BTCUSDT")
    assert response.status_code == 200
    analytics = response.json()["data"]
    assert analytics["trade_count"] == 0
    assert analytics["bucket_count"] == 0
    assert analytics["trade_coverage"] == "unknown"
    assert analytics["data"] == []


def test_market_flow_analytics_rejects_invalid_symbol():
    with make_client() as client:
        response = client.get("/v1/market/flow-analytics/BTC-USDT")
    assert response.status_code == 400


def test_market_assets_endpoint_returns_top_ranked_quotes():
    with make_client() as client:
        response = client.get("/v1/market/assets")
    assert response.status_code == 200
    body = response.json()
    assert body["ranking"] == "market_cap_desc"
    assert body["count"] == 1
    assert body["data"][0]["symbol"] == "BTC"
    assert body["stale"] is False


def test_market_search_returns_quote_and_handles_no_match():
    with make_client() as client:
        found = client.get("/v1/market/search?q=ETH")
        missing = client.get("/v1/market/search?q=not-a-real-coin")
        blank = client.get("/v1/market/search?q=%20%20")
    assert found.status_code == 200
    assert found.json()["data"][0]["id"] == "ethereum"
    assert missing.status_code == 200 and missing.json()["count"] == 0
    assert blank.status_code == 422


def test_market_search_includes_dex_pairs_with_chain_and_contract_identity():
    with make_client() as client:
        response = client.get("/v1/market/search?q=PEPE")
    assert response.status_code == 200
    body = response.json()
    dex_rows = [row for row in body["data"] if row.get("source") == "DEX Screener"]
    assert len(dex_rows) == 1
    assert dex_rows[0]["chain_id"] == "solana"
    assert dex_rows[0]["token_address"] == "mint-pepe"
    assert dex_rows[0]["dex_pair_count"] == 2
    assert [item["dex_id"] for item in dex_rows[0]["dex_pairs"]] == ["orca", "raydium"]
    assert body["dex_token_count"] == 1
    assert body["dex_pair_count"] == 2
    assert body["sources"]["dex_screener"] == "fresh"


def test_health_endpoint():
    with make_client() as client:
        response = client.get("/health")
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}
        ready = client.get("/ready")
        assert ready.status_code == 200
        assert ready.json() == {"status": "ready", "storage": "ready"}


def test_system_status_is_read_only_by_default():
    with make_client() as client:
        response = client.get("/v1/system/status")
        assert response.status_code == 200
        body = response.json()
        assert body["mode"] == "read_only_paper"
        assert body["live_execution_enabled"] is False
        assert body["storage"] == "ready"
        assert body["collector"]["status"] == "unknown"
        assert body["news_collector"]["status"] == "unknown"
        assert body["stablecoins"]["status"] == "unknown"
        assert body["protocol_incidents"]["status"] == "unknown"
        assert body["portfolio"]["status"] == "unknown"
        assert body["portfolio"]["details_redacted"] is True
        assert body["market_data"]["bitcoin_1m"]["status"] == "unknown"
        assert body["market_data"]["thorchain_pools"]["status"] == "unknown"


def test_system_status_does_not_let_fresh_samples_mask_degraded_stream_heartbeats():
    class DegradedStreamStore(MarketStore):
        async def get_latest_order_book_sample(self, symbol):
            if symbol != "BTCUSDT":
                return None
            return SimpleNamespace(
                observed_at=datetime.now(UTC),
                data_status="sequence_synchronised",
                last_update_id=123,
            )

        async def get_order_book_samples(self, symbol, hours=1, limit=240):
            return []

        async def get_aggregate_trades(self, symbol, *, start=None, limit=5000):
            if limit == 1:
                now = datetime.now(UTC)
                return [SimpleNamespace(event_time=now - timedelta(seconds=1))]
            return []

        async def get_service_heartbeat(self, service_name):
            if service_name in {"orderbook_btcusdt", "aggtrade_btcusdt"}:
                return SimpleNamespace(
                    status="degraded",
                    last_heartbeat_at=datetime.now(UTC),
                    last_success_at=datetime.now(UTC),
                    last_error="sequence gap",
                )
            return None

    with make_client(store=DegradedStreamStore("sqlite+aiosqlite:///:memory:")) as client:
        body = client.get("/v1/system/status").json()

    orderbook = body["stream_health"]["orderbook_btcusdt"]
    assert orderbook["sample"]["status"] == "healthy"
    assert orderbook["heartbeat"]["status"] == "degraded"
    assert orderbook["status"] == "degraded"
    aggtrade = body["stream_health"]["aggtrade_btcusdt"]
    assert aggtrade["sample"]["status"] == "healthy"
    assert aggtrade["heartbeat"]["status"] == "degraded"
    assert aggtrade["status"] == "degraded"


def test_system_status_reports_configured_eth_orderbook_and_aggregate_trade_streams():
    class ConfiguredEthStreamStore(MarketStore):
        async def get_latest_order_book_sample(self, symbol):
            if symbol == "ETHUSDT":
                return SimpleNamespace(
                    observed_at=datetime.now(UTC) - timedelta(seconds=2),
                    data_status="sequence_synchronised",
                    last_update_id=456,
                )
            return None

        async def get_order_book_samples(self, symbol, hours=1, limit=240):
            return []

        async def get_aggregate_trades(self, symbol, *, start=None, limit=5000):
            if symbol == "ETHUSDT" and limit == 1:
                return [SimpleNamespace(event_time=datetime.now(UTC) - timedelta(seconds=2))]
            return []

        async def get_service_heartbeat(self, service_name):
            if service_name in {"orderbook_ethusdt", "aggtrade_ethusdt"}:
                return SimpleNamespace(
                    status="healthy",
                    last_heartbeat_at=datetime.now(UTC),
                    last_success_at=datetime.now(UTC),
                    last_error=None,
                )
            return None

    with make_client(store=ConfiguredEthStreamStore("sqlite+aiosqlite:///:memory:")) as client:
        body = client.get("/v1/system/status").json()

    assert body["stream_health"]["orderbook_ethusdt"]["status"] == "healthy"
    assert body["stream_health"]["orderbook_ethusdt"]["sample"]["status"] == "healthy"
    assert body["stream_health"]["aggtrade_ethusdt"]["status"] == "healthy"
    assert body["stream_health"]["aggtrade_ethusdt"]["sample"]["status"] == "healthy"


def test_market_collector_degradation_does_not_contaminate_fresh_btc_candle():
    class DegradedGlobalCollectorStore(MarketStore):
        async def get_latest_btc_candle(self, symbol="BTCUSDT", interval="1m"):
            now = datetime.now(UTC)
            return SimpleNamespace(
                open_time=now - timedelta(seconds=30),
                close_time=now + timedelta(seconds=29),
            )

        async def get_service_heartbeat(self, service_name):
            if service_name == "market_collector":
                return SimpleNamespace(
                    status="degraded",
                    last_heartbeat_at=datetime.now(UTC),
                    last_success_at=datetime.now(UTC),
                    last_error="unrelated source unavailable",
                )
            return None

    with make_client(store=DegradedGlobalCollectorStore("sqlite+aiosqlite:///:memory:")) as client:
        body = client.get("/v1/system/status").json()

    assert body["collector"]["status"] == "degraded"
    assert body["market_data"]["bitcoin_1m"]["status"] == "healthy"


def test_thorchain_pools_are_persisted_and_history_is_available():
    with make_client() as client:
        response = client.get("/v1/thorchain/pools?status=available")
        assert response.status_code == 200
        body = response.json()
        assert body["source"] == "THORChain Midgard"
        assert body["count"] == 1
        assert body["persisted"] is True
        history = client.get("/v1/thorchain/pools/BTC.BTC/history?interval=day&count=30")
        assert history.status_code == 200
        assert history.json()["count"] == 2
        assert history.json()["source"] == "THORChain Midgard historical API"
        assert any(item["asset_depth"] == "123456.0000000000" for item in history.json()["data"])


def test_btc_candles_are_fetched_and_persisted():
    with make_client() as client:
        response = client.get("/v1/market/btc/candles?interval=1d&limit=10")
        assert response.status_code == 200
        body = response.json()
        assert body["source"] == "Binance Spot public market data"
        assert body["count"] == 1
        assert body["stale_fallback"] is False
        assert body["data_quality"]["is_stale"] is False
        assert body["data_quality"]["gap_count"] == 0
        assert body["data"][0]["close"] == "65000.0000000000"


def test_portal_homepage_is_served():
    with make_client() as client:
        response = client.get("/")
        assert response.status_code == 200
        assert "THORCHAIN BTC ACCUMULATOR" in response.text
        assert 'id="news"' in response.text
        assert "Новости крипторынка" in response.text
        assets = client.get("/assets/styles.css")
        assert assets.status_code == 200
        script = client.get("/assets/app.js")
        assert script.status_code == 200
        assert "/v1/news/latest" in script.text
        assert 'id="news-source-health"' in response.text
        assert "/v1/news/sources" in script.text
        assert "/v1/protection/inputs" in script.text
        assert "/v1/research/btc/history" in script.text
        assert "/v1/research/thorchain/btc-pool" in script.text
        assert "/v1/market/orderbook/" in script.text
        assert 'id="orderbook"' in response.text
        assert 'id="historical-research"' in response.text
        assert 'id="thorchain-historical-research"' in response.text
        assert 'id="protection-state"' in response.text
        assert 'id="protection-metrics"' in response.text
        assert "realized_volatility_5m_pct" in script.text
        assert "pool.change_pct" in script.text
        assert "btc_pool_price_divergence" in script.text
        assert "stablecoin_depeg" in script.text
        assert "protocol_incidents" in script.text
        assert "portfolio_exposure_and_nav" in script.text
        assert "УСТАРЕВШИЕ ДАННЫЕ" in script.text
        assert "Состояние кэша:" in script.text


def test_btc_data_quality_rejects_future_dated_candles():
    now = datetime.now(UTC)
    future = now + timedelta(minutes=5)
    candle = SimpleNamespace(open_time=future, close_time=future + timedelta(minutes=1))
    quality = _btc_data_quality([candle], "1m", stale_fallback=False, now=now)
    assert quality["future_dated"] is True
    assert quality["is_stale"] is True
    assert quality["status"] == "stale"


def test_btc_data_quality_requires_two_ordered_candles_for_continuity():
    now = datetime.now(UTC)
    first = SimpleNamespace(open_time=now - timedelta(minutes=2), close_time=now - timedelta(minutes=1))
    duplicate = SimpleNamespace(open_time=first.open_time, close_time=first.close_time)
    quality = _btc_data_quality([first, duplicate], "1m", stale_fallback=False, now=now)
    assert quality["sample_count"] == 2
    assert quality["continuity_status"] == "gaps_detected"
    assert quality["gap_count"] == 1


def test_btc_data_quality_rejects_fractional_age_above_staleness_limit():
    now = datetime.now(UTC)
    candle = SimpleNamespace(
        open_time=now - timedelta(seconds=150.9),
        close_time=now - timedelta(seconds=90),
    )
    quality = _btc_data_quality([candle], "1m", stale_fallback=False, now=now)
    assert quality["age_seconds"] == 150
    assert quality["is_stale"] is True
    assert quality["status"] == "stale"


def test_protection_source_state_rejects_fractional_age_above_limit():
    now = datetime.now(UTC)
    state = _protection_source_state(now - timedelta(seconds=180.9), now, 180)
    assert state["age_seconds"] == 180
    assert state["status"] == "stale"


def test_btc_data_quality_marks_old_observations_stale():
    old = datetime.now(UTC) - timedelta(days=3)
    candle = SimpleNamespace(open_time=old, close_time=old)
    quality = _btc_data_quality([candle], "1d", stale_fallback=False)
    assert quality["status"] == "stale"
    assert quality["is_stale"] is True


def test_btc_data_quality_detects_missing_candle_buckets():
    now = datetime.now(UTC)
    first = SimpleNamespace(open_time=now - timedelta(days=3), close_time=now - timedelta(days=2))
    second = SimpleNamespace(open_time=now, close_time=now)
    quality = _btc_data_quality([first, second], "1d", stale_fallback=False)
    assert quality["gap_count"] == 1
    assert quality["status"] == "gaps_detected"




def test_protection_source_state_rejects_future_dated_observations():
    now = datetime.now(UTC)
    state = _protection_source_state(now + timedelta(minutes=5), now, 180)
    assert state["status"] == "stale"
    assert state["future_dated"] is True
    assert state["age_seconds"] == 0


def test_system_status_exposes_market_data_freshness():
    with make_client() as client:
        client.get("/v1/market/btc/candles?interval=1m&limit=3")
        client.get("/v1/thorchain/pools")
        response = client.get("/v1/system/status")
        body = response.json()
        assert body["market_data"]["bitcoin_1m"]["status"] == "stale"
        assert body["market_data"]["thorchain_pools"]["status"] == "healthy"




def test_protection_inputs_endpoint_fails_closed_when_required_metrics_are_missing():
    with make_client() as client:
        response = client.get("/v1/protection/inputs")
        assert response.status_code == 200
        body = response.json()
        assert body["schema_version"] == "1.0"
        assert body["state"] == "blocked_unhealthy_inputs"
        assert body["coverage_complete"] is False
        assert body["new_risk_allowed"] is False
        assert body["execution_authorized"] is False
        assert "portfolio_exposure_and_nav" in body["missing_inputs"]
        assert body["inputs"]["btc_pool_price_divergence"]["status"] == "unknown"
        assert body["inputs"]["stablecoin_depeg"]["status"] == "unknown"
        assert body["inputs"]["protocol_incidents"]["status"] == "unknown"
        assert body["inputs"]["portfolio_exposure_and_nav"]["status"] == "unknown"
        assert body["inputs"]["portfolio_exposure_and_nav"]["details_redacted"] is True
        assert "total_nav_usd" not in body["inputs"]["portfolio_exposure_and_nav"]
        assert "stablecoin_depeg_status" in body["missing_inputs"]
        assert "protocol_incident_status" in body["missing_inputs"]
        assert "stablecoin_reserve_and_redemption_status" in body["missing_inputs"]
        assert body["inputs"]["bitcoin_1m"]["status"] == "unknown"
        assert body["inputs"]["thorchain_pool"]["status"] == "unknown"



def test_protection_snapshots_are_persisted_and_available_as_audit_events():
    with make_client() as client:
        response = client.get("/v1/protection/inputs")
        assert response.status_code == 200
        body = response.json()
        assert isinstance(body["audit_event_id"], int)
        events = client.get("/v1/protection/events?limit=10")
        assert events.status_code == 200
        assert events.json()["count"] == 1
        event = events.json()["data"][0]
        assert event["id"] == body["audit_event_id"]
        assert event["payload"]["new_risk_allowed"] is False
        assert event["payload"]["execution_authorized"] is False


def test_news_latest_endpoint_returns_persisted_feed_contract():
    with make_client() as client:
        response = client.get("/v1/news/latest?limit=10")
        assert response.status_code == 200
        assert response.json() == {
            "count": 0,
            "filters": {"severity": None, "tag": None},
            "data": [],
        }


def test_news_source_health_endpoint_returns_empty_contract():
    with make_client() as client:
        response = client.get("/v1/news/sources?limit=10")
        assert response.status_code == 200
        assert response.json()["count"] == 0
        assert response.json()["data"] == []
        assert response.json()["stale_after_seconds"] == 900


def test_news_source_health_endpoint_reports_first_poll_failure_as_degraded(tmp_path):
    import asyncio
    from bot.news import NewsSourceResult

    store = MarketStore(f"sqlite+aiosqlite:///{tmp_path / 'news-health.db'}")
    failed_poll = NewsSourceResult(
        source_id="sec", source_name="SEC", source_type="regulator_primary",
        trust_tier="primary", status="error", attempted_at=datetime.now(UTC),
        http_status=503, item_count=0, latest_published_at=None,
        error_code="HTTPStatusError",
    )

    async def seed():
        await store.initialize()
        await store.save_news_source_health([failed_poll])
        await store.close()

    asyncio.run(seed())
    with make_client(store=store) as client:
        response = client.get("/v1/news/sources")
        assert response.status_code == 200
        source = response.json()["data"][0]
        assert source["source_id"] == "sec"
        assert source["last_status"] == "error"
        assert source["availability"] == "degraded"
        assert source["last_http_status"] == 503
        assert source["last_error_code"] == "HTTPStatusError"


def test_protection_portfolio_endpoint_withholds_nav_without_private_config():
    with make_client() as client:
        response = client.get("/v1/protection/portfolio")
        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "unknown"
        assert body["reason"] == "portfolio_config_not_found"
        assert body["details_redacted"] is True
        assert "total_nav_usd" not in body
        assert body["new_risk_allowed"] is False


def test_public_portfolio_helpers_redact_positions_and_nav():
    private_snapshot = {
        "status": "healthy",
        "coverage_complete": True,
        "new_risk_allowed": False,
        "total_nav_usd": "9100.00",
        "positions": [{"asset": "BTC", "quantity": "0.1", "market_value_usd": "9000"}],
    }
    summary = _public_portfolio_summary(private_snapshot)
    payload = _redact_protection_payload({
        "state": "blocked_incomplete_inputs",
        "inputs": {"portfolio_exposure_and_nav": private_snapshot},
    })
    assert summary["status"] == "healthy"
    assert summary["details_redacted"] is True
    assert "total_nav_usd" not in summary
    assert "positions" not in summary
    assert "total_nav_usd" not in payload["inputs"]["portfolio_exposure_and_nav"]
    assert "positions" not in payload["inputs"]["portfolio_exposure_and_nav"]


def test_historical_research_endpoint_returns_cached_only_research_report():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    app = create_app(FakeThorchainClient(), FakeBTCClient(), store)
    with TestClient(app) as client:
        response = client.get("/v1/research/btc/history?days=90&horizons=1,7")
        assert response.status_code == 200
        body = response.json()
        assert body["research_only"] is True
        assert body["live_risk_gate_changed"] is False
        assert body["execution_authorized"] is False
        assert body["live_threshold_updated"] is False
        assert body["data_quality"]["status"] == "no_data"
        assert body["data_quality"]["candle_count"] == 0
        assert body["source"].endswith("local database cache")


def test_historical_research_endpoint_rejects_invalid_horizons():
    with make_client() as client:
        response = client.get("/v1/research/btc/history?horizons=0,999")
        assert response.status_code == 422
        response = client.get("/v1/research/btc/history?horizons=abc")
        assert response.status_code == 422


def test_historical_research_endpoint_uses_closed_cached_candles_and_reports_gaps():
    class HistoricalStore:
        is_sqlite = True

        def __init__(self, candles):
            self.candles = candles

        async def initialize(self):
            return None

        async def close(self):
            return None

        async def get_btc_candles(self, symbol="BTCUSDT", interval="1d", limit=365):
            assert symbol == "BTCUSDT"
            assert interval == "1d"
            return self.candles[-limit:]

    now = datetime.now(UTC)
    candles = []
    for index in range(140):
        opened = (now - timedelta(days=141 - index)).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        if index >= 70:
            opened += timedelta(days=1)
        candles.append(SimpleNamespace(
            symbol="BTCUSDT", interval="1d",
            open_time=opened,
            close_time=opened + timedelta(days=1) - timedelta(seconds=1),
            close=Decimal(str(100 + index)),
        ))
    app = create_app(FakeThorchainClient(), FakeBTCClient(), HistoricalStore(candles))
    with TestClient(app) as client:
        response = client.get("/v1/research/btc/history?days=365&horizons=1,7")
        assert response.status_code == 200
        body = response.json()
        assert body["data_quality"]["only_closed_candles"] is True
        assert body["data_quality"]["candle_count"] == 140
        assert body["data_quality"]["gap_count"] > 0
        assert body["horizons"]["1"]["sample_count"] < body["data_quality"]["candle_count"]
        assert body["execution_authorized"] is False


def test_thorchain_historical_research_uses_only_cached_daily_source_and_keeps_units_separate():
    class PoolHistoryStore:
        is_sqlite = True

        def __init__(self, rows):
            self.rows = rows
            self.requested_source = None

        async def initialize(self):
            return None

        async def close(self):
            return None

        async def get_pool_snapshots(self, pool, limit=365, source=None):
            assert pool == "BTC.BTC"
            self.requested_source = source
            return self.rows[-limit:]

        async def get_btc_candles(self, symbol="BTCUSDT", interval="1d", limit=365):
            return []

    now = datetime.now(UTC)
    rows = []
    for index in range(130):
        observed = (now - timedelta(days=131 - index)).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        if index >= 65:
            observed += timedelta(days=1)
        rows.append(SimpleNamespace(
            observed_at=observed,
            asset_depth=Decimal("0") if index == 0 else Decimal(str(10 + index)),
            rune_depth=Decimal(str(100 + index * 2)),
            liquidity_usd=None,
        ))
    store = PoolHistoryStore(rows)
    app = create_app(FakeThorchainClient(), FakeBTCClient(), store)
    with TestClient(app) as client:
        response = client.get("/v1/research/thorchain/btc-pool?days=365&horizons=1,7")
        assert response.status_code == 200
        body = response.json()
        assert store.requested_source == "thorchain_midgard_history"
        assert body["pool"] == "BTC.BTC"
        assert body["data_quality"]["observation_count"] == 130
        assert body["data_quality"]["gap_count"] > 0
        assert body["asset_depth"]["research_only"] is True
        assert body["asset_depth"]["excluded_nonpositive_observations"] == 1
        assert body["rune_depth"]["research_only"] is True
        assert body["liquidity_usd"]["observation_count"] == 0
        assert body["notice"].startswith("Asset and RUNE depths are separate units")
        assert body["btc_pool_correlation"]["research_only"] is True
        assert body["btc_pool_correlation"]["metrics"]["asset_depth"]["status"] == "insufficient_samples"
        assert body["btc_data_quality"]["daily_candle_count"] == 0
        assert body["live_threshold_updated"] is False
        assert body["execution_authorized"] is False


def test_thorchain_historical_research_rejects_invalid_horizons():
    with make_client() as client:
        response = client.get("/v1/research/thorchain/btc-pool?horizons=0,999")
        assert response.status_code == 422


def test_daily_btc_pool_correlation_aligns_midgard_end_of_day_and_requires_samples():
    from bot.historical_research import correlate_daily_returns

    start = datetime(2026, 1, 1, tzinfo=UTC)
    btc = []
    pool = []
    for index in range(40):
        btc.append({
            "timestamp": start + timedelta(days=index),
            "close": Decimal(str(100 + index * 2)),
        })
        # Midgard reports the state at the end of each daily bucket (00:00 UTC next day).
        pool.append({
            "timestamp": start + timedelta(days=index + 1),
            "asset_depth": Decimal(str(1000 + index * 5)),
            "rune_depth": Decimal(str(5000 + index * index * 3)),
            "liquidity_usd": None,
        })
    report = correlate_daily_returns(btc, pool, min_samples=30)
    asset = report["metrics"]["asset_depth"]
    rune = report["metrics"]["rune_depth"]
    usd = report["metrics"]["liquidity_usd"]
    assert asset["status"] == "calculated"
    assert asset["paired_sample_count"] == 39
    assert asset["pearson_r"] is not None and asset["pearson_r"] > 0.98
    assert rune["status"] == "calculated"
    assert rune["pearson_r"] is not None and rune["pearson_r"] < -0.98
    assert usd["status"] == "insufficient_samples"
    assert usd["pearson_r"] is None
    assert report["execution_authorized"] is False


def test_daily_btc_pool_correlation_does_not_bridge_missing_days():
    from bot.historical_research import correlate_daily_returns

    start = datetime(2026, 1, 1, tzinfo=UTC)
    btc = [{"timestamp": start + timedelta(days=i), "close": Decimal(str(100 + i))} for i in range(40)]
    pool = [{"timestamp": start + timedelta(days=i + (1 if i < 10 else 2)), "asset_depth": Decimal(str(200 + i))} for i in range(20)]
    report = correlate_daily_returns(btc, pool, pool_fields=("asset_depth",), min_samples=30)
    assert report["metrics"]["asset_depth"]["paired_sample_count"] < 30
    assert report["metrics"]["asset_depth"]["pearson_r"] is None


def test_order_book_endpoint_returns_read_only_liquidity_metrics():
    with make_client() as client:
        response = client.get("/v1/market/orderbook/BTCUSDT?limit=1000")
        assert response.status_code == 200
        body = response.json()
        assert body["symbol"] == "BTCUSDT"
        assert body["data_status"] == "snapshot_only"
        assert body["spread_bps"] == 200
        assert "0.1" in body["depth_quote"]
        assert body["quote_currency"] == "USDT"
        assert "depth_usd" not in body
        assert body["simulated_execution"]["10000"]["sell"]["fully_filled"] is True
        assert body["limitations"]


def test_order_book_endpoint_rejects_unsupported_depth_limit():
    with make_client() as client:
        response = client.get("/v1/market/orderbook/BTCUSDT?limit=2000")
        assert response.status_code == 400


def test_order_book_api_falls_back_to_explicit_rest_snapshot_and_history_endpoint():
    with make_client() as client:
        response = client.get("/v1/market/orderbook/BTCUSDT?limit=1000")
        assert response.status_code == 200
        assert response.json()["data_status"] == "snapshot_only"
        history = client.get("/v1/market/orderbook/BTCUSDT/history?hours=1")
        assert history.status_code == 200
        assert history.json()["count"] == 0


def test_protection_inputs_keep_order_book_missing_until_stream_is_synchronised():
    with make_client() as client:
        response = client.get("/v1/protection/inputs")
        assert response.status_code == 200
        body = response.json()
        assert "sequence_synchronised_centralized_order_book_depth_and_exit_cost" in body["missing_inputs"]
        assert body["inputs"]["centralized_order_book_liquidity"]["status"] == "unknown"
        assert body["new_risk_allowed"] is False



def test_copy_trading_leaderboard_is_exchange_reported_and_not_verified():
    with make_client() as client:
        response = client.get(
            "/v1/copy-trading/leaderboard?inst_type=SWAP&sort_type=pnl_ratio&page=2&limit=5"
        )
        assert response.status_code == 200
        body = response.json()
        assert body["source"] == "okx_public_lead_traders"
        assert body["trust_tier"] == "B"
        assert body["ranking_eligible"] is False
        assert body["page"] == 2
        trader = body["traders"][0]
        assert trader["nickname"] == "Test trader"
        assert trader["pnl_90d"] == "1500"
        assert trader["pnl_ratio_90d"] == "0.15"
        assert trader["ranking_eligible"] is False
        assert "не является" in body["notice"]


def test_copy_trading_leaderboard_rejects_unsupported_filters():
    with make_client() as client:
        response = client.get("/v1/copy-trading/leaderboard?sort_type=unknown")
        assert response.status_code == 422


def test_copy_trading_trader_profile_exposes_coverage_and_never_verified():
    with make_client() as client:
        response = client.get("/v1/copy-trading/traders/ABCDEF0123456789?last_days=3")
        assert response.status_code == 200
        body = response.json()
        assert body["unique_code"] == "ABCDEF0123456789"
        assert body["trust_tier"] == "B"
        assert body["ranking_eligible"] is False
        assert body["coverage"]["complete_lifetime_equity_curve"] is False
        assert body["current_positions"][0]["lever"] == "2"


def test_copy_trading_trader_profile_rejects_bad_query_parameters():
    with make_client() as client:
        response = client.get("/v1/copy-trading/traders/ABCDEF0123456789?last_days=9")
        assert response.status_code == 422


def test_copy_trading_leaderboard_uses_shared_ttl_cache():
    source = FakeOKXCopyTradingClient()
    with make_client(source) as client:
        first = client.get("/v1/copy-trading/leaderboard")
        second = client.get("/v1/copy-trading/leaderboard")
        assert first.status_code == second.status_code == 200
        assert source.leaderboard_calls == 1


def test_copy_trading_profile_uses_shared_ttl_cache():
    source = FakeOKXCopyTradingClient()
    with make_client(source) as client:
        path = "/v1/copy-trading/traders/ABCDEF0123456789?last_days=3"
        first = client.get(path)
        second = client.get(path)
        assert first.status_code == second.status_code == 200
        assert source.profile_calls == 1



def test_copy_trading_leaderboard_serves_marked_stale_cache_on_upstream_failure(monkeypatch):
    from bot import api as api_module

    clock = [100.0]
    monkeypatch.setattr(api_module.time, "monotonic", lambda: clock[0])
    source = FakeOKXCopyTradingClient()
    with make_client(source) as client:
        first = client.get("/v1/copy-trading/leaderboard")
        assert first.status_code == 200
        assert first.json()["cache"]["status"] == "fresh"
        clock[0] += 601
        source.fail_leaderboard = True
        stale = client.get("/v1/copy-trading/leaderboard")
        assert stale.status_code == 200
        assert stale.json()["cache"]["status"] == "stale"
        assert stale.json()["cache"]["age_seconds"] == 601
        assert source.leaderboard_calls == 2


def test_copy_trading_profile_serves_marked_stale_cache_on_upstream_failure(monkeypatch):
    from bot import api as api_module

    clock = [200.0]
    monkeypatch.setattr(api_module.time, "monotonic", lambda: clock[0])
    source = FakeOKXCopyTradingClient()
    with make_client(source) as client:
        path = "/v1/copy-trading/traders/ABCDEF0123456789?last_days=3"
        first = client.get(path)
        assert first.status_code == 200
        assert first.json()["cache"]["status"] == "fresh"
        clock[0] += 1801
        source.fail_profiles = True
        stale = client.get(path)
        assert stale.status_code == 200
        assert stale.json()["cache"]["status"] == "stale"
        assert stale.json()["cache"]["age_seconds"] == 1801
        assert source.profile_calls == 2


def test_hyperliquid_collection_cycle_admin_endpoint_requires_bearer_token(monkeypatch):
    from types import SimpleNamespace

    class CycleStore:
        is_sqlite = True

        async def initialize(self):
            return None

        async def close(self):
            return None

        async def get_hyperliquid_collection_cycles(self, root_account=None, *, limit=100):
            cycle = SimpleNamespace(
                cycle_id="b7c05b4f-31a5-43d6-baf2-8d0f9f72d69a",
                root_account="0x" + "1" * 40,
                started_at=datetime(2026, 12, 18, tzinfo=UTC),
                finished_at=datetime(2026, 12, 18, 1, tzinfo=UTC),
                status="partial",
                cycle_payload={
                    "summary": {"accounts_collected": 1, "source_failures": 1},
                    "errors": [{"scope": "fills", "code": "TimeoutError"}],
                    "accounts": [{
                        "account": "0x" + "1" * 40,
                        "status": "partial",
                        "source_snapshot_refs": {
                            "account_family": 1, "fills": None, "funding": 3,
                            "non_funding_ledger": 4, "portfolio": 5, "vault_discovery": 6,
                        },
                        "source_status": {
                            "account_family": "saved", "fills": "failed", "funding": "saved",
                            "non_funding_ledger": "saved", "portfolio": "saved",
                            "vault_discovery": "saved",
                        },
                        "audit_run_id": 7,
                        "coverage_flags": ["fills_history_incomplete"],
                        "raw_provider_payload": {"must_not_be_exposed": True},
                    }],
                },
            )
            if root_account is not None and root_account.lower() != cycle.root_account:
                return []
            return [cycle][:limit]

    monkeypatch.setenv("ADMIN_API_TOKEN", "test-admin-token-0123456789-abcdef012345")
    with make_client(store=CycleStore()) as client:
        assert client.get("/v1/admin/hyperliquid/collection-cycles").status_code == 401
        assert client.get(
            "/v1/admin/hyperliquid/collection-cycles",
            headers={"Authorization": "Bearer wrong-token"},
        ).status_code == 401
        response = client.get(
            "/v1/admin/hyperliquid/collection-cycles?limit=10",
            headers={"Authorization": "Bearer test-admin-token-0123456789-abcdef012345"},
        )
        assert response.status_code == 200
        assert response.headers["cache-control"] == "no-store, private"
        assert response.headers["pragma"] == "no-cache"
        body = response.json()
        assert body["count"] == 1
        cycle = body["cycles"][0]
        assert cycle["status"] == "partial"
        assert cycle["accounts"][0]["source_snapshot_refs"]["fills"] is None
        assert cycle["accounts"][0]["source_status"]["fills"] == "failed"
        assert cycle["accounts"][0]["audit_run_id"] == 7
        assert cycle["verified_return_available"] is False
        assert cycle["ranking_eligible"] is False
        assert "raw_provider_payload" not in response.text
        assert "must_not_be_exposed" not in response.text


def test_hyperliquid_collection_cycle_admin_endpoint_is_disabled_without_token(monkeypatch):
    class EmptyCycleStore:
        is_sqlite = True

        async def initialize(self):
            return None

        async def close(self):
            return None

        async def get_hyperliquid_collection_cycles(self, root_account=None, *, limit=100):
            return []

    with make_client(store=EmptyCycleStore()) as client:
        monkeypatch.delenv("ADMIN_API_TOKEN", raising=False)
        response = client.get(
            "/v1/admin/hyperliquid/collection-cycles",
            headers={"Authorization": "Bearer any-token"},
        )
        assert response.status_code == 503
        monkeypatch.setenv("ADMIN_API_TOKEN", "too-short")
        weak_secret = client.get(
            "/v1/admin/hyperliquid/collection-cycles",
            headers={"Authorization": "Bearer too-short"},
        )
        assert weak_secret.status_code == 503


def test_admin_token_is_optional_and_injected_only_into_api_container():
    from pathlib import Path
    import yaml

    compose = yaml.safe_load(Path("docker-compose.yml").read_text())
    api_environment = compose["services"]["api"]["environment"]
    assert api_environment["ADMIN_API_TOKEN"] == "${ADMIN_API_TOKEN:-}"
    for service_name, service in compose["services"].items():
        if service_name != "api":
            assert "ADMIN_API_TOKEN" not in service.get("environment", {})


def test_admin_reconciliation_endpoint_exposes_coverage_report_without_raw_source_data(monkeypatch):
    from types import SimpleNamespace

    account = "0x" + "5" * 40

    class AuditStore:
        is_sqlite = True

        async def initialize(self):
            return None

        async def close(self):
            return None

        async def get_hyperliquid_reconciliation_runs(self, requested_account, *, limit=100):
            if requested_account != account:
                return []
            return [SimpleNamespace(
                id=12,
                generated_at=datetime(2026, 12, 18, tzinfo=UTC),
                report_hash="a" * 64,
                source_snapshot_refs={
                    "account_family": 1, "fills": 2, "funding": 3,
                    "non_funding_ledger": 4, "portfolio": 5, "vault_discovery": 6,
                },
                report_payload={
                    "classification": "coverage_only_unverified",
                    "report": {
                        "account": account,
                        "candidate_external_inflow_usdc": "100.25",
                        "fills_history_complete": False,
                        "flags": ["fills_history_incomplete"],
                        "verified_return_available": False,
                        "ranking_eligible": False,
                    },
                    "raw_provider_payload": {"secret": "must_not_be_exposed"},
                },
            )][:limit]

    token = "admin-reconciliation-test-token-0123456789"
    monkeypatch.setenv("ADMIN_API_TOKEN", token)
    with make_client(store=AuditStore()) as client:
        response = client.get(
            f"/v1/admin/hyperliquid/accounts/{account}/reconciliation-runs?limit=10",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 200
        assert response.headers["cache-control"] == "no-store, private"
        body = response.json()
        assert body["account"] == account
        assert body["count"] == 1
        run = body["runs"][0]
        assert run["classification"] == "coverage_only_unverified"
        assert run["report"]["candidate_external_inflow_usdc"] == "100.25"
        assert run["source_snapshot_refs"]["portfolio"] == 5
        assert run["verified_return_available"] is False
        assert run["ranking_eligible"] is False
        assert run["report"]["verified_return_available"] is False
        assert run["report"]["ranking_eligible"] is False
        assert "raw_provider_payload" not in response.text
        assert "must_not_be_exposed" not in response.text
        invalid = client.get(
            "/v1/admin/hyperliquid/accounts/not-an-address/reconciliation-runs",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert invalid.status_code == 422


def test_admin_notification_outbox_endpoint_exposes_status_but_not_message_content(monkeypatch):
    from types import SimpleNamespace

    class OutboxStore:
        is_sqlite = True

        async def initialize(self):
            return None

        async def close(self):
            return None

        async def get_notification_outbox_status(self):
            return {
                "total": 2, "pending": 1, "sending": 0, "sent": 1,
                "oldest_pending_at": datetime(2026, 12, 18, tzinfo=UTC),
                "oldest_sending_at": None,
            }

        async def get_recent_notification_outbox_events(self, *, limit=100):
            return [
                SimpleNamespace(
                    id=1, channel="telegram", event_type="fault", status="pending",
                    attempts=2, created_at=datetime(2026, 12, 18, tzinfo=UTC),
                    next_attempt_at=datetime(2026, 12, 18, 0, 1, tzinfo=UTC),
                    lease_until=None, sent_at=None,
                    last_error_code="telegram_delivery_failed",
                    message="sensitive alert body", signature=["private fault details"],
                ),
                SimpleNamespace(
                    id=2, channel="telegram", event_type="recovery", status="sent",
                    attempts=1, created_at=datetime(2026, 12, 18, 0, 2, tzinfo=UTC),
                    next_attempt_at=datetime(2026, 12, 18, 0, 2, tzinfo=UTC),
                    lease_until=None, sent_at=datetime(2026, 12, 18, 0, 3, tzinfo=UTC),
                    last_error_code=None,
                    message="sensitive recovery body", signature=["private fault details"],
                ),
            ][:limit]

    token = "admin-outbox-test-token-0123456789-abcdef"
    monkeypatch.setenv("ADMIN_API_TOKEN", token)
    with make_client(store=OutboxStore()) as client:
        response = client.get(
            "/v1/admin/notifications/outbox?status=pending&limit=10",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 200
        assert response.headers["cache-control"] == "no-store, private"
        body = response.json()
        assert body["summary"]["pending"] == 1
        assert body["summary"]["sent"] == 1
        assert body["filter"] == {"status": "pending", "limit": 10}
        assert len(body["events"]) == 1
        event = body["events"][0]
        assert event["event_type"] == "fault"
        assert event["status"] == "pending"
        assert event["attempts"] == 2
        assert "message" not in event
        assert "signature" not in event
        assert "sensitive alert body" not in response.text
        assert "private fault details" not in response.text
        invalid = client.get(
            "/v1/admin/notifications/outbox?status=failed",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert invalid.status_code == 422


def test_market_search_keeps_base_token_quote_when_deepest_pool_matches_quote_side():
    class QuoteSideFirstDexClient:
        async def search_pairs(self, query, *, limit=20):
            now = datetime.now(UTC).isoformat()
            common = {
                "id": "dex:ethereum:target-token",
                "symbol": "TGT", "name": "Target", "market_cap_rank": None,
                "chain_id": "ethereum", "token_address": "target-token",
                "source": "DEX Screener",
            }
            return {
                "data": [
                    {
                        **common, "dex_id": "uniswap", "pair_address": "quote-deep",
                        "pair_url": "https://dexscreener.com/ethereum/quote-deep",
                        "liquidity_usd": 100000, "total_volume": 50000,
                        "current_price": None, "matched_token_role": "quote",
                    },
                    {
                        **common, "dex_id": "sushiswap", "pair_address": "base-shallow",
                        "pair_url": "https://dexscreener.com/ethereum/base-shallow",
                        "liquidity_usd": 25000, "total_volume": 10000,
                        "current_price": 0.25, "market_cap": 250000,
                        "price_change_percentage_1h": 1.5,
                        "price_change_percentage_24h": 4.0,
                        "matched_token_role": "base",
                    },
                ],
                "source": "DEX Screener", "status": "fresh", "stale": False,
                "age_seconds": 0, "observed_at": now,
            }

    with make_client(dex_search_client=QuoteSideFirstDexClient()) as client:
        response = client.get("/v1/market/search?q=target-token")

    assert response.status_code == 200
    token = next(row for row in response.json()["data"] if row.get("source") == "DEX Screener")
    assert token["liquidity_usd"] == 100000
    assert token["current_price"] == 0.25
    assert token["price_change_percentage_24h"] == 4.0
    assert token["dex_pair_count"] == 2


def test_market_search_reports_only_liquid_distinct_venue_price_spread():
    class CrossDexClient:
        async def search_pairs(self, query, *, limit=20):
            now = datetime.now(UTC).isoformat()
            common = {
                "id": "dex:ethereum:spread-token", "symbol": "SPR",
                "name": "Spread Token", "market_cap_rank": None,
                "chain_id": "ethereum", "token_address": "spread-token",
                "source": "DEX Screener", "matched_token_role": "base",
                "liquidity_status": "reported", "market_data_warnings": [],
            }
            def pair(dex_id, address, price, liquidity):
                return {
                    **common, "dex_id": dex_id, "pair_address": address,
                    "pair_url": f"https://dexscreener.com/ethereum/{address}",
                    "current_price": price, "market_cap": None,
                    "price_change_percentage_1h": None,
                    "price_change_percentage_24h": None,
                    "liquidity_usd": liquidity, "total_volume": 10000,
                }
            return {
                "data": [
                    pair("uniswap", "pool-a", 1.00, 100000),
                    pair("sushiswap", "pool-b", 1.04, 80000),
                    pair("uniswap", "pool-c", 0.90, 90000),
                    pair("thin-dex", "pool-thin", 1.20, 2000),
                ],
                "source": "DEX Screener", "status": "fresh", "stale": False,
                "age_seconds": 0, "observed_at": now,
            }

    with make_client(dex_search_client=CrossDexClient()) as client:
        response = client.get("/v1/market/search?q=spread-token")

    assert response.status_code == 200
    token = next(row for row in response.json()["data"] if row.get("source") == "DEX Screener")
    # Same venue pools are collapsed for the comparison, and the low-liquidity
    # venue is excluded from this indicative metric.
    assert token["cross_dex_venue_count"] == 2
    assert token["cross_dex_price_spread_pct"] == 4.0
    assert token["cross_dex_quote_quality"] == "indicative"

    
def test_market_search_suppresses_cross_dex_spread_when_source_is_stale():
    class StaleCrossDexClient:
        async def search_pairs(self, query, *, limit=20):
            now = datetime.now(UTC).isoformat()
            common = {
                "id": "dex:ethereum:stale-token", "symbol": "STL",
                "name": "Stale Token", "market_cap_rank": None,
                "chain_id": "ethereum", "token_address": "stale-token",
                "source": "DEX Screener", "matched_token_role": "base",
                "liquidity_status": "reported", "market_data_warnings": [],
            }
            def pair(dex_id, address, price):
                return {
                    **common, "dex_id": dex_id, "pair_address": address,
                    "pair_url": f"https://dexscreener.com/ethereum/{address}",
                    "current_price": price, "market_cap": None,
                    "price_change_percentage_1h": None,
                    "price_change_percentage_24h": None,
                    "liquidity_usd": 100000, "total_volume": 10000,
                }
            return {
                "data": [
                    pair("uniswap", "stale-a", 1.00),
                    pair("sushiswap", "stale-b", 1.10),
                ],
                "source": "DEX Screener", "status": "stale", "stale": True,
                "age_seconds": 3600, "observed_at": now,
            }

    with make_client(dex_search_client=StaleCrossDexClient()) as client:
        response = client.get("/v1/market/search?q=stale-token")

    assert response.status_code == 200
    token = next(row for row in response.json()["data"] if row.get("source") == "DEX Screener")
    assert token["cross_dex_price_spread_pct"] is None
    assert token["cross_dex_venue_count"] == 0
    assert token["cross_dex_quote_quality"] == "stale_source"


def test_admin_risk_audit_endpoint_requires_auth_and_returns_no_store_history(monkeypatch):
    from types import SimpleNamespace

    class RiskAuditStore:
        is_sqlite = True

        async def initialize(self):
            return None

        async def close(self):
            return None

        async def get_risk_events(self, *, limit=100):
            return [
                SimpleNamespace(
                    id=7,
                    event_key="risk-event-7",
                    state="PROTECT",
                    profile_version="paper-v1",
                    created_at=datetime(2026, 12, 18, tzinfo=UTC),
                    payload_hash="a" * 64,
                    payload={
                        "reasons": ["protect_drawdown_threshold_reached"],
                        "current_drawdown_pct": 6.25,
                        "new_entries_blocked": True,
                    },
                )
            ][:limit]

    token = "admin-risk-test-token-0123456789-abcdef"
    monkeypatch.setenv("ADMIN_API_TOKEN", token)
    with make_client(store=RiskAuditStore()) as client:
        unauthorized = client.get("/v1/admin/risk/events")
        assert unauthorized.status_code == 401
        response = client.get(
            "/v1/admin/risk/events?limit=10",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 200
        assert response.headers["cache-control"] == "no-store, private"
        body = response.json()
        assert body["count"] == 1
        event = body["events"][0]
        assert event["state"] == "PROTECT"
        assert event["profile_version"] == "paper-v1"
        assert event["payload"]["current_drawdown_pct"] == 6.25
        assert event["payload"]["new_entries_blocked"] is True


def test_admin_paper_portfolio_endpoints_require_auth_and_return_virtual_accounting(monkeypatch):
    class PaperStore:
        is_sqlite = True

        async def initialize(self):
            return None

        async def close(self):
            return None

        async def get_paper_portfolios(self, *, limit=100):
            return [{
                "strategy_id": "thorchain-btc-accumulator",
                "base_currency": "USD",
                "initial_cash": "1000.0000000000",
                "cash_balance": "899.0000000000",
                "status": "ACTIVE",
                "live_execution_enabled": False,
            }][:limit]

        async def get_paper_portfolio(self, strategy_id, *, event_limit=100):
            if strategy_id != "thorchain-btc-accumulator":
                return None
            return {
                "strategy_id": strategy_id,
                "base_currency": "USD",
                "initial_cash": "1000.0000000000",
                "cash_balance": "899.0000000000",
                "status": "ACTIVE",
                "positions": [{
                    "asset": "BTC",
                    "quantity": "0.0100000000",
                    "average_cost": "10100.0000000000",
                    "cost_basis": "101.0000000000",
                }],
                "events": [{
                    "event_key": "paper-fill-001",
                    "event_type": "FILL",
                    "fee": "1.0000000000",
                    "cash_delta": "-101.0000000000",
                    "realized_pnl": "0E-10",
                    "risk_event_key": "risk-001",
                }][:event_limit],
                "accounting_method": "weighted_average_cost",
                "live_execution_enabled": False,
            }

        async def get_paper_equity_history(self, strategy_id, *, limit=500):
            if strategy_id != "thorchain-btc-accumulator":
                return None
            return {
                "strategy_id": strategy_id,
                "snapshot_count": 1,
                "max_drawdown_pct": "0",
                "points": [{
                    "snapshot_key": "equity-001",
                    "equity_usd": "1000.0000000000",
                    "drawdown_pct": "0",
                }][:limit],
                "live_execution_enabled": False,
            }

    token = "admin-paper-test-token-0123456789-abcdef"
    monkeypatch.setenv("ADMIN_API_TOKEN", token)
    with make_client(store=PaperStore()) as client:
        unauthorized = client.get("/v1/admin/paper/portfolios")
        assert unauthorized.status_code == 401

        headers = {"Authorization": f"Bearer {token}"}
        listing = client.get("/v1/admin/paper/portfolios?limit=10", headers=headers)
        assert listing.status_code == 200
        assert listing.headers["cache-control"] == "no-store, private"
        assert listing.json()["count"] == 1
        assert listing.json()["portfolios"][0]["cash_balance"] == "899.0000000000"
        assert listing.json()["portfolios"][0]["live_execution_enabled"] is False

        detail = client.get(
            "/v1/admin/paper/portfolios/thorchain-btc-accumulator?event_limit=10",
            headers=headers,
        )
        assert detail.status_code == 200
        assert detail.headers["cache-control"] == "no-store, private"
        body = detail.json()["portfolio"]
        assert body["positions"][0]["asset"] == "BTC"
        assert body["events"][0]["risk_event_key"] == "risk-001"
        assert body["accounting_method"] == "weighted_average_cost"
        assert body["live_execution_enabled"] is False

        missing = client.get("/v1/admin/paper/portfolios/unknown", headers=headers)
        assert missing.status_code == 404

        equity_unauthorized = client.get(
            "/v1/admin/paper/portfolios/thorchain-btc-accumulator/equity"
        )
        assert equity_unauthorized.status_code == 401

        equity = client.get(
            "/v1/admin/paper/portfolios/thorchain-btc-accumulator/equity?limit=25",
            headers=headers,
        )
        assert equity.status_code == 200
        assert equity.headers["cache-control"] == "no-store, private"
        assert equity.headers["pragma"] == "no-cache"
        assert equity.json()["source"] == "internal_paper_equity_snapshots"
        assert equity.json()["history"]["points"][0]["snapshot_key"] == "equity-001"
        assert equity.json()["history"]["live_execution_enabled"] is False

        missing_equity = client.get(
            "/v1/admin/paper/portfolios/unknown/equity", headers=headers
        )
        assert missing_equity.status_code == 404
        invalid_limit = client.get(
            "/v1/admin/paper/portfolios/thorchain-btc-accumulator/equity?limit=5001",
            headers=headers,
        )
        assert invalid_limit.status_code == 422




def test_admin_paper_observer_status_is_authenticated_bounded_and_read_only(monkeypatch):
    token = "admin-paper-observer-token-0123456789"
    monkeypatch.setenv("ADMIN_API_TOKEN", token)
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    strategy_id = "observer-api-test"
    run_id = "observer-api-test-run"
    asyncio.run(store.initialize())
    asyncio.run(store.open_paper_portfolio(
        strategy_id=strategy_id,
        initial_cash="1000",
        event_key="observer-api-test-deposit",
    ))
    asyncio.run(start_paper_run(
        store,
        run_id=run_id,
        strategy_id=strategy_id,
        config={"provider": "test", "live_execution_enabled": False},
    ))

    with make_client(store=store) as client:
        unauthorized = client.get(f"/v1/admin/paper/observer/{run_id}")
        assert unauthorized.status_code == 401
        response = client.get(
            f"/v1/admin/paper/observer/{run_id}",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 200
        assert response.headers["cache-control"] == "no-store, private"
        assert response.headers["pragma"] == "no-cache"
        body = response.json()
        assert body["source"] == "internal_paper_observer"
        assert body["run"]["status"] == "RUNNING"
        assert body["run"]["observations_count"] == 0
        assert body["run"]["recent_observations"] == []
        assert body["run"]["recent_observations_limit"] == 50
        assert body["run"]["scheduler_health"]["status"] == "awaiting_first_cycle"
        assert body["run"]["quote_freshness"]["status"] == "unknown"
        assert body["run"]["live_execution_enabled"] is False
        missing = client.get(
            "/v1/admin/paper/observer/unknown",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert missing.status_code == 404
        assert client.get(
            f"/v1/admin/paper/observer/{run_id}?extra=1",
            headers={"Authorization": f"Bearer {token}"},
        ).status_code == 200



def test_system_status_rejects_future_dated_market_data_and_collector_heartbeat():
    class FutureTimestampStore(MarketStore):
        def __init__(self, database_url):
            super().__init__(database_url)
            self.future = datetime.now(UTC) + timedelta(minutes=5)

        async def get_latest_btc_candle(self, symbol="BTCUSDT", interval="1m"):
            return SimpleNamespace(
                open_time=self.future,
                close_time=self.future + timedelta(minutes=1) - timedelta(milliseconds=1),
            )

        async def get_latest_pool_snapshot(self, pool=None):
            return SimpleNamespace(observed_at=self.future)

        async def get_service_heartbeat(self, service_name):
            if service_name == "market_collector":
                return SimpleNamespace(
                    status="healthy",
                    last_heartbeat_at=self.future,
                    last_success_at=self.future,
                    last_error=None,
                )
            return None

    with make_client(store=FutureTimestampStore("sqlite+aiosqlite:///:memory:")) as client:
        body = client.get("/v1/system/status").json()

    assert body["market_data"]["bitcoin_1m"]["status"] == "stale"
    assert body["market_data"]["bitcoin_1m"]["future_dated"] is True
    assert body["market_data"]["bitcoin_1m"]["age_seconds"] == 0
    assert body["market_data"]["thorchain_pools"]["status"] == "stale"
    assert body["market_data"]["thorchain_pools"]["future_dated"] is True
    assert body["collector"]["status"] == "stale"
    assert body["collector"]["future_dated"] is True


def test_system_status_reports_recent_btc_candle_continuity():
    class CandleHistoryStore(MarketStore):
        def __init__(self, database_url):
            super().__init__(database_url)
            now = datetime.now(UTC)
            first = now - timedelta(minutes=2)
            self.candles = [
                SimpleNamespace(open_time=first + timedelta(minutes=i), close_time=first + timedelta(minutes=i + 1) - timedelta(milliseconds=1))
                for i in range(3)
            ]

        async def get_latest_btc_candle(self, symbol="BTCUSDT", interval="1m"):
            return self.candles[-1]

        async def get_btc_candles(self, symbol="BTCUSDT", interval="1m", limit=365):
            return self.candles[-limit:]

    with make_client(store=CandleHistoryStore("sqlite+aiosqlite:///:memory:")) as client:
        body = client.get("/v1/system/status").json()

    btc = body["market_data"]["bitcoin_1m"]
    assert btc["history_status"] == "healthy"
    assert btc["history_count"] == 3
    assert btc["history_gap_count"] == 0
    assert btc["history_future_dated"] is False


def test_system_status_uses_candle_open_time_when_current_kline_close_is_in_future():
    class CurrentOpenCandleStore(MarketStore):
        async def get_latest_btc_candle(self, symbol="BTCUSDT", interval="1m"):
            now = datetime.now(UTC)
            return SimpleNamespace(
                open_time=now - timedelta(seconds=30),
                close_time=now + timedelta(seconds=29),
            )

    with make_client(store=CurrentOpenCandleStore("sqlite+aiosqlite:///:memory:")) as client:
        body = client.get("/v1/system/status").json()

    btc = body["market_data"]["bitcoin_1m"]
    assert btc["status"] == "healthy"
    assert btc["future_dated"] is False
    assert btc["candle_closed"] is False
    assert btc["freshness_basis"] == "candle_open_time"


def test_market_trade_flow_rejects_future_dated_collector_heartbeat():
    class FutureHeartbeatStore(MarketStore):
        async def get_aggregate_trades(self, symbol, *, start=None, limit=5000):
            now = datetime.now(UTC)
            return [SimpleNamespace(
                aggregate_trade_id=901,
                price=Decimal("100"),
                quantity=Decimal("1"),
                quote_quantity=Decimal("100"),
                aggressor_side="buy",
                trade_time=now - timedelta(seconds=1),
                event_time=now - timedelta(seconds=1),
            )]

        async def get_service_heartbeat(self, service_name):
            return SimpleNamespace(
                status="healthy",
                last_heartbeat_at=datetime.now(UTC) + timedelta(minutes=5),
            )

        async def get_latest_order_book_sample(self, symbol):
            return None

    with make_client(store=FutureHeartbeatStore("sqlite+aiosqlite:///:memory:")) as client:
        body = client.get("/v1/market/trade-flow/BTCUSDT").json()

    assert body["trade_freshness"] == "fresh"
    assert body["freshness"] == "stale"
    assert body["heartbeat_future_dated"] is True



def test_system_status_reports_auxiliary_collector_health_and_configuration(monkeypatch):
    monkeypatch.setenv("COPY_TRADING_LOOP", "1")
    monkeypatch.setenv("COPY_TRADING_REFRESH_INTERVAL_SECONDS", "21600")
    monkeypatch.setenv("HYPERLIQUID_ACCOUNTS", "0x" + "1" * 40)
    monkeypatch.setenv("HYPERLIQUID_REFRESH_INTERVAL_SECONDS", "21600")

    class AuxiliaryHeartbeatStore(MarketStore):
        async def get_service_heartbeat(self, service_name):
            if service_name in {"okx_copy_trading_collector", "hyperliquid_collector"}:
                now = datetime.now(UTC)
                return SimpleNamespace(
                    status="healthy",
                    last_heartbeat_at=now,
                    last_success_at=now,
                    last_error=None,
                )
            return None

    with make_client(store=AuxiliaryHeartbeatStore("sqlite+aiosqlite:///:memory:")) as client:
        body = client.get("/v1/system/status").json()

    auxiliary = body["auxiliary_collectors"]
    assert auxiliary["okx_copy_trading"]["status"] == "healthy"
    assert auxiliary["okx_copy_trading"]["refresh_interval_seconds"] == 21600
    assert auxiliary["hyperliquid"]["status"] == "healthy"
    assert auxiliary["hyperliquid"]["configured"] is True


def test_system_status_marks_unconfigured_hyperliquid_explicitly(monkeypatch):
    monkeypatch.setenv("COPY_TRADING_LOOP", "0")
    monkeypatch.delenv("HYPERLIQUID_ACCOUNTS", raising=False)
    with make_client(store=MarketStore("sqlite+aiosqlite:///:memory:")) as client:
        body = client.get("/v1/system/status").json()

    assert body["auxiliary_collectors"]["okx_copy_trading"]["status"] == "disabled"
    assert body["auxiliary_collectors"]["hyperliquid"]["status"] == "not_configured"



def test_system_status_handles_unavailable_storage_for_auxiliary_collectors(monkeypatch):
    monkeypatch.setenv("COPY_TRADING_LOOP", "1")
    monkeypatch.delenv("HYPERLIQUID_ACCOUNTS", raising=False)

    class UnavailableStore(MarketStore):
        async def check_ready(self):
            raise RuntimeError("database unavailable")

    with make_client(store=UnavailableStore("sqlite+aiosqlite:///:memory:")) as client:
        response = client.get("/v1/system/status")

    assert response.status_code == 200
    auxiliary = response.json()["auxiliary_collectors"]
    assert auxiliary["okx_copy_trading"]["status"] == "unavailable"
    assert auxiliary["okx_copy_trading"]["configured"] is True
    assert auxiliary["hyperliquid"]["status"] == "unavailable"
    assert auxiliary["hyperliquid"]["configured"] is False


def test_api_lifespan_wires_opt_in_btc_paper_valuation_scheduler(monkeypatch):
    captured = []

    async def fake_scheduler(**kwargs):
        captured.append(kwargs)
        await asyncio.Event().wait()

    monkeypatch.setattr("bot.api.run_paper_btc_valuation_scheduler", fake_scheduler)
    monkeypatch.setenv("PAPER_BTC_VALUATION_ENABLED", "true")
    monkeypatch.setenv("PAPER_BTC_VALUATION_STRATEGY_ID", "btc-accumulator")
    monkeypatch.setenv(
        "PAPER_BTC_VALUATION_APPROVED_SOURCE_IDS",
        json.dumps(["venue-a", "venue-b", "venue-c"]),
    )
    monkeypatch.setenv("PAPER_BTC_VALUATION_INTERVAL_SECONDS", "300")
    monkeypatch.setenv("PAPER_BTC_VALUATION_REQUIRED_SOURCES", "3")
    monkeypatch.setenv("PAPER_VALUATION_ENABLED", "false")
    monkeypatch.setenv("PAPER_OBSERVER_ENABLED", "false")

    store = MarketStore("sqlite+aiosqlite:///:memory:")
    app = create_app(
        FakeThorchainClient(),
        FakeBTCClient(),
        store,
        FakeOKXCopyTradingClient(),
        FakeMarketCatalogClient(),
        FakeDexSearchClient(),
    )

    async def exercise_lifespan():
        async with app.router.lifespan_context(app):
            await asyncio.sleep(0)
            assert len(captured) == 1
            kwargs = captured[0]
            assert kwargs["store"] is store
            assert kwargs["research_store"].sessions is store.sessions
            assert kwargs["settings"].enabled is True
            assert kwargs["settings"].strategy_id == "btc-accumulator"
            assert kwargs["settings"].approved_source_ids == frozenset({
                "venue-a", "venue-b", "venue-c",
            })

    asyncio.run(exercise_lifespan())


def test_venue_selection_endpoint_fails_closed_without_persisted_evidence():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    app = create_app(FakeThorchainClient(), FakeBTCClient(), store)
    with TestClient(app) as client:
        response = client.get(
            "/v1/market/venue-selection/BTCUSDT"
            "?base_asset=BTC&quote_asset=USDT"
        )
        assert response.status_code == 200
        body = response.json()
        assert body["active_provider"] is None
        assert body["selection_reason"] == "no_eligible_venue_fail_closed"
        assert body["execution_enabled"] is False
        assert body["market_type"] == "spot"


def test_venue_selection_endpoint_rejects_mismatched_market_identity():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    app = create_app(FakeThorchainClient(), FakeBTCClient(), store)
    with TestClient(app) as client:
        response = client.get(
            "/v1/market/venue-selection/BTCUSDT"
            "?base_asset=BTC&quote_asset=USD"
        )
        assert response.status_code == 400


def test_venue_selection_recomputes_persisted_trade_digest(monkeypatch):
    now = datetime.now(UTC)
    snapshot_digest = "a" * 64
    book_evidence_digest = hashlib.sha256(
        b"bybit_spot-spot-l2-snapshot-v1:" + bytes.fromhex(snapshot_digest)
    ).hexdigest()
    normalized_book = {
        "instrument": "BTCUSDT", "sequence_id": "500",
        "bids": [["49999", "1"]], "asks": [["50001", "1"]],
    }
    normalized_book_digest = hashlib.sha256(json.dumps(
        normalized_book, sort_keys=True, separators=(",", ":"),
        ensure_ascii=False, allow_nan=False,
    ).encode("utf-8")).hexdigest()
    book = SimpleNamespace(
        provider_id="bybit_spot",
        instrument="BTCUSDT",
        base_asset="BTC",
        quote_asset="USDT",
        market_type="spot",
        source_id="bybit_spot_l2",
        endpoint_id="bybit_v5_public_spot_ws",
        upstream_ids=["exchange:bybit"],
        sequence_id="500",
        sequence_metadata={"update_id": 500, "cross_sequence": 72},
        received_at=now,
        evidence_sha256=book_evidence_digest,
        snapshot_payload_sha256=snapshot_digest,
        raw_payload_sha256=snapshot_digest,
        normalized_book_sha256=normalized_book_digest,
        evidence_hash_semantics="provider_spot_l2_chain_v1",
        previous_evidence_sha256=None,
        applied_event_count=0,
        observation_payload={"bids": normalized_book["bids"], "asks": normalized_book["asks"]},
    )
    trade = SimpleNamespace(
        provider_id="bybit_spot",
        instrument="BTCUSDT",
        base_asset="BTC",
        quote_asset="USDT",
        market_type="spot",
        source_id="bybit_spot_trades",
        endpoint_id="bybit_v5_public_spot_ws",
        upstream_ids=["exchange:bybit"],
        venue_trade_id="bybit-trade-1",
        event_time=now - timedelta(seconds=1),
        received_at=now,
        side="buy",
        price="50000",
        base_quantity="0.01",
        quote_quantity="500",
        raw_payload_sha256="c" * 64,
        trade_payload={"id": "bybit-trade-1"},
    )
    canonical_trade = {
        "provider_id": "bybit_spot",
        "instrument": "BTCUSDT",
        "market_type": "spot",
        "venue_trade_id": "bybit-trade-1",
        "side": "buy",
        "price": "50000",
        "base_quantity": "0.01",
        "quote_quantity": "500",
        "event_time": trade.event_time.isoformat(),
    }
    trade.normalized_payload_sha256 = hashlib.sha256(json.dumps(
        canonical_trade, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
    ).encode("utf-8")).hexdigest()

    store = MarketStore("sqlite+aiosqlite:///:memory:")

    async def get_books(instrument):
        assert instrument == "BTCUSDT"
        return [book]

    async def get_trades(instrument, *, provider_id=None, start=None, limit_per_provider=100):
        assert instrument == "BTCUSDT"
        return {"bybit_spot": [trade]}

    monkeypatch.setattr(store, "get_venue_spot_l2_evidence", get_books)
    monkeypatch.setattr(store, "get_venue_spot_trade_evidence", get_trades)
    app = create_app(FakeThorchainClient(), FakeBTCClient(), store)

    with TestClient(app) as client:
        url = "/v1/market/venue-selection/BTCUSDT?base_asset=BTC&quote_asset=USDT"
        valid = client.get(url)
        assert valid.status_code == 200
        assert valid.json()["active_provider"] == "bybit_spot"

        trade.normalized_payload_sha256 = "d" * 64
        tampered = client.get(url)
        assert tampered.status_code == 200
        assert tampered.json()["active_provider"] is None
        assert tampered.json()["providers"]["bybit_spot"]["trade_integrity_valid"] is False


def test_okx_venue_selection_recomputes_book_and_raw_trade_integrity(monkeypatch):
    now = datetime.now(UTC)
    event_time = datetime.fromtimestamp(int(now.timestamp() * 1000) / 1000, tz=UTC)
    snapshot_digest = "a" * 64
    sequence_metadata = {"seq_id": 100, "prev_seq_id": -1, "action": "snapshot"}
    metadata_digest = hashlib.sha256(json.dumps(
        sequence_metadata, sort_keys=True, separators=(",", ":"),
        ensure_ascii=False, allow_nan=False,
    ).encode("utf-8")).hexdigest()
    book_chain = hashlib.sha256(
        b"okx_spot-spot-l2-snapshot-v2:"
        + bytes.fromhex(snapshot_digest)
        + bytes.fromhex(metadata_digest)
    ).hexdigest()
    normalized_book = {
        "instrument": "BTCUSDT",
        "sequence_id": "100",
        "bids": [["49999", "1"]],
        "asks": [["50001", "2"]],
    }
    normalized_digest = hashlib.sha256(json.dumps(
        normalized_book, sort_keys=True, separators=(",", ":"),
        ensure_ascii=False, allow_nan=False,
    ).encode("utf-8")).hexdigest()
    book = SimpleNamespace(
        provider_id="okx_spot",
        instrument="BTCUSDT",
        base_asset="BTC",
        quote_asset="USDT",
        market_type="spot",
        source_id="okx_spot_l2",
        endpoint_id="okx_spot_public_ws",
        upstream_ids=["exchange:okx"],
        sequence_semantics="okx_seq_id_prev_seq_id",
        sequence_id="100",
        sequence_metadata=sequence_metadata,
        event_time=event_time,
        received_at=now,
        snapshot_received_at=now,
        persisted_at=now,
        snapshot_payload_sha256=snapshot_digest,
        raw_payload_sha256=snapshot_digest,
        normalized_book_sha256=normalized_digest,
        previous_evidence_sha256=None,
        evidence_sha256=book_chain,
        evidence_hash_semantics="okx_spot_l2_seqid_chain_v2",
        applied_event_count=0,
        observation_payload={"bids": normalized_book["bids"], "asks": normalized_book["asks"]},
    )
    event_ms = int(event_time.timestamp() * 1000)
    raw = {
        "instId": "BTC-USDT", "tradeId": "987", "px": "50000.5",
        "sz": "0.01", "side": "buy", "count": "2", "source": "0",
        "ts": str(event_ms),
    }
    raw_digest = hashlib.sha256(json.dumps(
        raw, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")).hexdigest()
    trade = SimpleNamespace(
        provider_id="okx_spot",
        instrument="BTCUSDT",
        base_asset="BTC",
        quote_asset="USDT",
        market_type="spot",
        source_id="okx_spot_trades",
        endpoint_id="okx_spot_public_ws",
        upstream_ids=["exchange:okx"],
        venue_trade_id="987",
        event_time=event_time,
        received_at=now,
        persisted_at=now,
        side="buy",
        price="50000.5",
        base_quantity="0.01",
        quote_quantity="500.005",
        raw_payload_sha256=raw_digest,
        trade_payload=raw,
    )
    canonical_trade = {
        "provider_id": "okx_spot",
        "instrument": "BTCUSDT",
        "market_type": "spot",
        "venue_trade_id": "987",
        "side": "buy",
        "price": "50000.5",
        "base_quantity": "0.01",
        "quote_quantity": "500.005",
        "event_time": event_time.isoformat(),
    }
    trade.normalized_payload_sha256 = hashlib.sha256(json.dumps(
        canonical_trade, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
    ).encode("utf-8")).hexdigest()

    store = MarketStore("sqlite+aiosqlite:///:memory:")

    async def get_books(instrument):
        assert instrument == "BTCUSDT"
        return [book]

    async def get_trades(instrument, *, provider_id=None, start=None, limit_per_provider=100):
        assert instrument == "BTCUSDT"
        return {"okx_spot": [trade]}

    monkeypatch.setattr(store, "get_venue_spot_l2_evidence", get_books)
    monkeypatch.setattr(store, "get_venue_spot_trade_evidence", get_trades)
    app = create_app(FakeThorchainClient(), FakeBTCClient(), store)
    with TestClient(app) as client:
        url = "/v1/market/venue-selection/BTCUSDT?base_asset=BTC&quote_asset=USDT"
        valid = client.get(url)
        assert valid.status_code == 200
        assert valid.json()["active_provider"] == "okx_spot"

        # Native OKX sequence metadata must agree with the snapshot/update state.
        book.sequence_metadata["prev_seq_id"] = 99
        invalid_prev = client.get(url)
        assert invalid_prev.status_code == 200
        assert invalid_prev.json()["active_provider"] is None
        book.sequence_metadata["prev_seq_id"] = -1

        book.sequence_metadata["action"] = "update"
        book.sequence_metadata["prev_seq_id"] = 99
        invalid_action = client.get(url)
        assert invalid_action.status_code == 200
        assert invalid_action.json()["active_provider"] is None
        assert invalid_action.json()["providers"]["okx_spot"]["book_integrity_valid"] is False
        book.sequence_metadata["action"] = "snapshot"
        book.sequence_metadata["prev_seq_id"] = -1

        trade.trade_payload["px"] = "50001"
        raw_tampered = client.get(url)
        assert raw_tampered.status_code == 200
        assert raw_tampered.json()["active_provider"] is None
        assert raw_tampered.json()["providers"]["okx_spot"]["trade_integrity_valid"] is False
        trade.trade_payload["px"] = "50000.5"

        book.observation_payload["bids"] = [["49998", "1"]]
        book_tampered = client.get(url)
        assert book_tampered.status_code == 200
        assert book_tampered.json()["active_provider"] is None
        assert book_tampered.json()["providers"]["okx_spot"]["book_integrity_valid"] is False


def test_binance_venue_selection_verifies_native_l2_checkpoint_hash(monkeypatch):
    now = datetime.now(UTC)
    snapshot_digest = "a" * 64
    event_digest = "b" * 64
    snapshot_chain = hashlib.sha256(
        b"binance-spot-l2-snapshot-v1:" + bytes.fromhex(snapshot_digest)
    ).hexdigest()
    event_chain = hashlib.sha256(
        b"binance-spot-l2-bridge-v1:"
        + bytes.fromhex(snapshot_chain)
        + bytes.fromhex(event_digest)
    ).hexdigest()
    normalized_book = {
        "symbol": "BTCUSDT",
        "last_update_id": 101,
        "bids": [["49999", "1"]],
        "asks": [["50001", "1"]],
    }
    normalized_digest = hashlib.sha256(json.dumps(
        normalized_book, sort_keys=True, separators=(",", ":"),
        ensure_ascii=False, allow_nan=False,
    ).encode("utf-8")).hexdigest()
    checkpoint_digest = hashlib.sha256(
        b"binance-spot-l2-checkpoint-v1:"
        + bytes.fromhex(event_chain)
        + bytes.fromhex(normalized_digest)
    ).hexdigest()
    book = SimpleNamespace(
        provider_id="binance",
        instrument="BTCUSDT",
        base_asset="BTC",
        quote_asset="USDT",
        market_type="spot",
        source_id="binance_spot_l2",
        endpoint_id="binance_spot_ws_diff_depth+rest_depth_snapshot",
        upstream_ids=["exchange:binance"],
        sequence_semantics="binance_diff_depth_update_id_bridge_v1",
        sequence_id="101",
        sequence_metadata={
            "snapshot_update_id": 100,
            "first_update_id": 101,
            "latest_update_id": 101,
            "checkpoint_event_payload_sha256": [event_digest],
        },
        event_time=now - timedelta(seconds=1),
        received_at=now,
        snapshot_received_at=now - timedelta(seconds=2),
        persisted_at=now,
        snapshot_payload_sha256=snapshot_digest,
        raw_payload_sha256=event_digest,
        normalized_book_sha256=normalized_digest,
        previous_evidence_sha256=None,
        evidence_sha256=checkpoint_digest,
        evidence_hash_semantics=(
            "binance_spot_l2_snapshot_ws_event_chain_normalized_book_checkpoint_v3"
        ),
        applied_event_count=1,
        observation_payload={"bids": [["49999", "1"]], "asks": [["50001", "1"]]},
    )
    def make_trade(trade_id: int, event_time: datetime, *, rest: bool = False):
        event_time = datetime.fromtimestamp(
            int(event_time.timestamp() * 1000) / 1000, tz=UTC,
        )
        event_ms = int(event_time.timestamp() * 1000)
        payload = (
            {"a": trade_id, "p": "50000", "q": "0.01",
             "f": trade_id, "l": trade_id, "T": event_ms, "m": False}
            if rest else
            {"e": "aggTrade", "E": event_ms, "s": "BTCUSDT",
             "a": trade_id, "p": "50000", "q": "0.01", "T": event_ms, "m": False}
        )
        raw_digest = hashlib.sha256(json.dumps(
            payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")).hexdigest()
        row = SimpleNamespace(
            provider_id="binance",
            instrument="BTCUSDT",
            base_asset="BTC",
            quote_asset="USDT",
            market_type="spot",
            source_id="binance_spot_trades",
            endpoint_id=(
                "binance_spot_rest_aggtrades" if rest else "binance_spot_ws_aggtrade"
            ),
            upstream_ids=["exchange:binance"],
            venue_trade_id=str(trade_id),
            event_time=event_time,
            received_at=now,
            persisted_at=now,
            side="buy",
            price="50000",
            base_quantity="0.01",
            quote_quantity="500",
            raw_payload_sha256=raw_digest,
            trade_payload=payload,
        )
        canonical_trade = {
            "provider_id": "binance",
            "instrument": "BTCUSDT",
            "market_type": "spot",
            "venue_trade_id": str(trade_id),
            "side": "buy",
            "price": "50000",
            "base_quantity": "0.01",
            "quote_quantity": "500",
            "event_time": event_time.isoformat(),
        }
        row.normalized_payload_sha256 = hashlib.sha256(json.dumps(
            canonical_trade, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
        ).encode("utf-8")).hexdigest()
        return row

    trades = [
        make_trade(101, now - timedelta(seconds=1)),
        make_trade(102, now, rest=True),
    ]
    store = MarketStore("sqlite+aiosqlite:///:memory:")

    async def get_books(instrument):
        assert instrument == "BTCUSDT"
        return [book]

    async def get_trades(instrument, *, provider_id=None, start=None, limit_per_provider=100):
        assert instrument == "BTCUSDT"
        return {"binance": trades}

    monkeypatch.setattr(store, "get_venue_spot_l2_evidence", get_books)
    monkeypatch.setattr(store, "get_venue_spot_trade_evidence", get_trades)
    app = create_app(FakeThorchainClient(), FakeBTCClient(), store)
    with TestClient(app) as client:
        url = "/v1/market/venue-selection/BTCUSDT?base_asset=BTC&quote_asset=USDT"
        valid = client.get(url)
        assert valid.status_code == 200
        assert valid.json()["active_provider"] == "binance"
        assert valid.json()["providers"]["binance"]["trade_sequence_valid"] is True

        trades[0].trade_payload["a"] = 999
        earlier_row_tampered = client.get(url)
        assert earlier_row_tampered.status_code == 200
        assert earlier_row_tampered.json()["active_provider"] is None
        assert earlier_row_tampered.json()["providers"]["binance"]["trade_sequence_valid"] is False
        trades[0].trade_payload["a"] = 101

        trades[1].trade_payload["a"] = 999
        raw_tampered = client.get(url)
        assert raw_tampered.status_code == 200
        assert raw_tampered.json()["active_provider"] is None
        assert raw_tampered.json()["providers"]["binance"]["trade_integrity_valid"] is False
        trades[1].trade_payload["a"] = 102

        trades[1].venue_trade_id = "103"
        gap_tampered = client.get(url)
        assert gap_tampered.status_code == 200
        assert gap_tampered.json()["active_provider"] is None
        assert gap_tampered.json()["providers"]["binance"]["trade_sequence_valid"] is False
        trades[1].venue_trade_id = "102"

        book.sequence_metadata["checkpoint_event_payload_sha256"] = ["d" * 64]
        tampered = client.get(url)
        assert tampered.status_code == 200
        assert tampered.json()["active_provider"] is None
        assert tampered.json()["providers"]["binance"]["book_integrity_valid"] is False


@pytest.mark.asyncio
async def test_okx_real_adapter_collector_storage_and_api_selection_end_to_end(tmp_path):
    """Exercise native OKX messages through persistence and the read-only selector."""
    now = datetime.now(UTC)
    event_ms = int(now.timestamp() * 1000)
    instrument = "ETH-USDC"
    adapter = OKXSpotBTCUSDTAdapter(instrument=instrument)

    book = adapter.apply_book_message(
        {
            "arg": {"channel": "books", "instId": instrument},
            "action": "snapshot",
            "data": [{
                "ts": str(event_ms),
                "seqId": 501,
                "prevSeqId": -1,
                "bids": [["3000", "2"]],
                "asks": [["3001", "3"]],
            }],
        },
        received_at=now,
    )
    trade = adapter.parse_trade_message(
        {
            "arg": {"channel": "trades", "instId": instrument},
            "data": [{
                "instId": instrument,
                "tradeId": "9001",
                "px": "3000.5",
                "sz": "0.25",
                "side": "buy",
                "count": "1",
                "source": "0",
                "ts": str(event_ms),
            }],
        },
        received_at=now,
    )
    assert book is not None

    class NativeObservationSupervisor:
        def __init__(self):
            self.on_book = None
            self.on_trade = None
            self.on_session_start = None

        async def run_forever(self):
            await self.on_session_start()
            await self.on_book(book)
            await self.on_trade(trade)

    store = MarketStore(f"sqlite+aiosqlite:///{tmp_path / 'okx-e2e.db'}")
    await store.initialize()
    try:
        health = []

        async def on_health(provider, market, state, detail, row_id):
            health.append((provider, market, state, row_id))

        await run_okx_spot_evidence_collector(
            store=store,
            instrument=instrument,
            on_health=on_health,
            supervisor=NativeObservationSupervisor(),
        )
        assert [row[2] for row in health] == ["starting", "healthy"]

        persisted_books = await store.get_venue_spot_l2_evidence(
            "ETHUSDC", provider_id="okx_spot",
        )
        persisted_trades = await store.get_venue_spot_trade_evidence(
            "ETHUSDC", provider_id="okx_spot", limit_per_provider=5,
        )
        assert len(persisted_books) == 1
        assert len(persisted_trades["okx_spot"]) == 1
        assert persisted_books[0].sequence_metadata == {
            "seq_id": 501, "prev_seq_id": -1, "action": "snapshot",
        }
        assert persisted_trades["okx_spot"][0].trade_payload["tradeId"] == "9001"

        app = create_app(FakeThorchainClient(), FakeBTCClient(), store)
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            response = await client.get(
                "/v1/market/venue-selection/ETHUSDC"
                "?base_asset=ETH&quote_asset=USDC"
            )

        assert response.status_code == 200
        payload = response.json()
        assert payload["active_provider"] == "okx_spot"
        assert payload["execution_enabled"] is False
        assert payload["providers"]["okx_spot"]["book_integrity_valid"] is True
        assert payload["providers"]["okx_spot"]["trade_integrity_valid"] is True
    finally:
        await store.close()


@pytest.mark.parametrize("break_history", [False, True])
def test_kraken_venue_selection_requires_complete_persisted_l2_history(
    monkeypatch, break_history,
):
    from decimal import Decimal
    from bot.kraken_spot_v2_adapter import (
        KrakenSpotV2Adapter, kraken_v2_book_checksum,
    )
    from bot.kraken_spot_v2_evidence_collector import (
        build_kraken_l2_evidence, build_kraken_trade_evidence,
    )

    now = datetime.now(UTC)
    adapter = KrakenSpotV2Adapter()
    bids = {Decimal("60000.00"): Decimal("1.25")}
    asks = {Decimal("60001.00"): Decimal("2.5")}
    message = {
        "channel": "book", "type": "snapshot", "data": [{
            "symbol": "BTC/USD",
            "bids": [{"price": "60000.00", "qty": "1.25"}],
            "asks": [{"price": "60001.00", "qty": "2.5"}],
            "checksum": kraken_v2_book_checksum(bids, asks),
            "timestamp": now.isoformat(),
        }],
    }
    observation = adapter.apply_book_message(message, received_at=now)
    book_payload = build_kraken_l2_evidence(observation)
    book_payload["id"] = 10
    book_payload["persisted_at"] = now
    book = SimpleNamespace(**book_payload)

    trade_message = {
        "channel": "trade", "type": "update", "data": [{
            "symbol": "BTC/USD", "trade_id": 321, "side": "buy",
            "price": "60000.5", "qty": "0.01",
            "timestamp": now.isoformat(), "ord_type": "market",
        }],
    }
    trade_observation = adapter.parse_trade_message(
        trade_message, received_at=now,
    )[0]
    trade = SimpleNamespace(**build_kraken_trade_evidence(
        trade_observation, base_asset="BTC", quote_asset="USD",
    ))

    history = [book]
    if break_history:
        # The latest persisted update has no preceding snapshot in the bounded history.
        update_message = {
            "channel": "book", "type": "update", "data": [{
                "symbol": "BTC/USD",
                "bids": [{"price": "60000.00", "qty": "1.3"}],
                "asks": [{"price": "60001.00", "qty": "2.5"}],
                "checksum": kraken_v2_book_checksum(
                    {Decimal("60000.00"): Decimal("1.3")}, asks,
                ),
                "timestamp": (now + timedelta(milliseconds=1)).isoformat(),
            }],
        }
        update_observation = adapter.apply_book_message(
            update_message, received_at=now + timedelta(milliseconds=1),
        )
        update_payload = build_kraken_l2_evidence(update_observation)
        update_payload["id"] = 11
        update_payload["persisted_at"] = now + timedelta(milliseconds=1)
        book = SimpleNamespace(**update_payload)
        history = [book]

    store = MarketStore("sqlite+aiosqlite:///:memory:")

    async def get_books(instrument):
        assert instrument == "BTCUSD"
        return [book]

    async def get_history(instrument, *, provider_id, limit=5001):
        assert instrument == "BTCUSD"
        assert provider_id == "kraken_spot"
        return history

    async def get_trades(instrument, *, provider_id=None, start=None, limit_per_provider=100):
        assert instrument == "BTCUSD"
        return {"kraken_spot": [trade]}

    monkeypatch.setattr(store, "get_venue_spot_l2_evidence", get_books)
    monkeypatch.setattr(store, "get_venue_spot_l2_evidence_history", get_history)
    monkeypatch.setattr(store, "get_venue_spot_trade_evidence", get_trades)
    app = create_app(FakeThorchainClient(), FakeBTCClient(), store)

    with TestClient(app) as client:
        response = client.get(
            "/v1/market/venue-selection/BTCUSD?base_asset=BTC&quote_asset=USD",
        )
    assert response.status_code == 200
    body = response.json()
    assert body["providers"]["kraken_spot"]["book_integrity_valid"] is (
        not break_history
    )
    assert body["active_provider"] is None
    assert body["execution_enabled"] is False
