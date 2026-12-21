from copy import deepcopy
from datetime import UTC, datetime

import pytest

from bot.market_data_quality import MarketDataEvidenceProvider, MarketDataQualityReport


def payloads(now=None):
    now = now or datetime.now(UTC)
    timestamp = now.isoformat()
    healthy_stream = {
        "status": "healthy",
        "heartbeat": {"status": "healthy", "age_seconds": 1, "future_dated": False},
        "sample": {"status": "healthy", "age_seconds": 1, "future_dated": False},
    }
    system = {
        "storage": "ready",
        "live_execution_enabled": False,
        "market_data": {
            "bitcoin_1m": {"status": "healthy", "age_seconds": 30, "future_dated": False, "history_status": "healthy", "history_count": 5, "history_gap_count": 0, "history_future_dated": False, "last_candle_close_time": timestamp, "last_observed_at": timestamp}
        },
        "stream_health": {
            "aggtrade_btcusdt": deepcopy(healthy_stream),
            "orderbook_btcusdt": deepcopy(healthy_stream),
        },
    }
    flow = {
        "symbol": "BTCUSDT",
        "data": {
            "trade_coverage": "contiguous_in_sample",
            "trades_truncated": False,
            "trade_id_gap_count": 0,
            "duplicate_trade_id_count": 0,
            "future_dated_trade_count": 0,
            "source_health": {
                "aggregate_trades": {
                    "status": "fresh",
                    "collector_heartbeat": "healthy",
                    "heartbeat_age_seconds": 1,
                    "heartbeat_future_dated": False,
                    "trade_freshness": "fresh",
                    "source_id": "binance_spot_aggtrade",
                    "provider": "binance",
                    "market_type": "spot",
                    "endpoint_ids": ["binance_spot_ws_aggtrade"],
                    "upstream_roots": ["binance.com"],
                    "payload_sha256": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
                    "ingested_at": timestamp,
                    "provenance_valid": True,
                    "trade_age_seconds": 1,
                    "last_trade_time": timestamp,
                },
                "orderbook": {
                    "status": "healthy",
                    "collector_heartbeat": "healthy",
                    "heartbeat_age_seconds": 1,
                    "heartbeat_future_dated": False,
                    "sample": {
                        "status": "healthy",
                        "age_seconds": 1,
                        "last_observed_at": timestamp,
                        "symbol": "BTCUSDT",
                        "venue": "binance",
                        "provider": "binance",
                        "source_id": "binance_spot_l2",
                        "source": "binance_spot_diff_depth",
                        "market_type": "spot",
                        "endpoint_id": "binance_spot_ws_diff_depth+rest_depth_snapshot",
                        "upstream_roots": ["binance.com"],
                        "payload_sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
                        "provenance_sha256": "cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc",
                        "sequence_id": "12345",
                        "received_at": timestamp,
                        "provenance_valid": True,
                        "best_bid": "59999",
                        "best_ask": "60001",
                        "quote_currency": "USDT",
                        "last_update_id": 12345,
                        "exchange_event_time": timestamp,
                    },
                },
            },
            "data": [{"orderbook_context": {
                "status": "fresh",
                "data_status": "sequence_synchronised",
                "quote_currency": "USDT",
                "spread_bps": "0.3333",
                "depth_imbalance": "0.1",
            }}],
        },
    }
    return system, flow, now


def test_market_data_quality_requires_all_current_btc_sources():
    system, flow, now = payloads()
    report = MarketDataQualityReport.from_payload(system, flow, now=now)
    assert report.is_healthy is True
    assert report.reasons == ()
    assert report.to_payload()["execution_authorized"] is False


@pytest.mark.parametrize(
    ("mutate", "reason"),
    [
        (lambda s, f: s.update(storage="unavailable"), "storage_not_ready"),
        (lambda s, f: s["market_data"]["bitcoin_1m"].update(history_status="gaps_detected"), "bitcoin_candle_history_not_contiguous"),
        (lambda s, f: s["market_data"]["bitcoin_1m"].update(history_count=1), "bitcoin_candle_history_insufficient"),
        (lambda s, f: s["market_data"]["bitcoin_1m"].update(history_gap_count=1), "bitcoin_candle_history_gap_count_invalid_or_nonzero"),
        (lambda s, f: s["market_data"]["bitcoin_1m"].update(history_future_dated=True), "bitcoin_candle_history_future_or_unknown"),
        (lambda s, f: s["stream_health"]["aggtrade_btcusdt"].update(status="degraded"), "aggregate_trade_stream_not_healthy"),
        (lambda s, f: s["stream_health"]["orderbook_btcusdt"]["heartbeat"].update(future_dated=True), "orderbook_heartbeat_future_or_unknown"),
        (lambda s, f: f["data"].update(trade_coverage="incomplete"), "trade_coverage_not_contiguous"),
        (lambda s, f: f["data"].update(trades_truncated=True), "trade_history_truncated_or_unknown"),
        (lambda s, f: f["data"]["source_health"]["orderbook"]["sample"].update(status="stale"), "flow_orderbook_sample_not_healthy"),
        (lambda s, f: f["data"]["source_health"]["orderbook"]["sample"].pop("source_id"), "flow_orderbook_provenance_missing_invalid_or_untrusted"),
        (lambda s, f: f["data"]["source_health"]["aggregate_trades"].pop("source_id"), "flow_trade_provenance_missing_invalid_or_untrusted"),
        (lambda s, f: f["data"]["source_health"]["aggregate_trades"].update(payload_sha256="eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee"), "flow_trade_provenance_missing_invalid_or_untrusted"),
        (lambda s, f: f["data"]["source_health"]["orderbook"]["sample"].update(upstream_roots=["unknown"]), "flow_orderbook_provenance_missing_invalid_or_untrusted"),
        (lambda s, f: f["data"]["source_health"]["orderbook"]["sample"].update(provenance_sha256="dddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddd"), "flow_orderbook_provenance_missing_invalid_or_untrusted"),
        (lambda s, f: f["data"]["source_health"]["orderbook"]["sample"].pop("received_at"), "flow_orderbook_receive_timestamp_invalid_or_stale"),
        (lambda s, f: f["data"]["source_health"]["aggregate_trades"].update(heartbeat_age_seconds=31), "flow_trade_heartbeat_age_invalid_or_stale"),
    ],
)
def test_market_data_quality_blocks_missing_stale_or_partial_evidence(mutate, reason):
    system, flow, now = payloads()
    mutate(system, flow)
    report = MarketDataQualityReport.from_payload(system, flow, now=now)
    assert report.is_healthy is False
    assert report.status == "blocked"
    assert reason in report.reasons



def test_market_data_quality_rejects_fractional_trade_age_above_freshness_limit():
    system, flow, now = payloads()
    flow["data"]["source_health"]["aggregate_trades"]["trade_age_seconds"] = 30.9

    report = MarketDataQualityReport.from_payload(system, flow, now=now)

    assert report.is_healthy is False
    assert "flow_trade_age_invalid_or_stale" in report.reasons


def test_market_data_quality_blocks_candle_history_that_lags_latest_trade():
    system, flow, now = payloads()
    system["market_data"]["bitcoin_1m"]["last_candle_close_time"] = (
        now.replace(microsecond=0) - __import__("datetime").timedelta(seconds=60)
    ).isoformat()
    report = MarketDataQualityReport.from_payload(system, flow, now=now)
    assert report.is_healthy is False
    assert "bitcoin_candle_lags_latest_trade" in report.reasons

    system, flow, now = payloads()
    system["market_data"]["bitcoin_1m"].pop("last_candle_close_time")
    report = MarketDataQualityReport.from_payload(system, flow, now=now)
    assert report.is_healthy is False
    assert "bitcoin_candle_close_timestamp_missing_or_invalid" in report.reasons


def test_market_data_quality_blocks_missing_or_invalid_depth_update_identity():
    system, flow, now = payloads()
    sample = flow["data"]["source_health"]["orderbook"]["sample"]
    sample.pop("last_update_id")
    report = MarketDataQualityReport.from_payload(system, flow, now=now)
    assert report.is_healthy is False
    assert "flow_orderbook_update_identity_missing_or_invalid" in report.reasons

    system, flow, now = payloads()
    flow["data"]["source_health"]["orderbook"]["sample"]["last_update_id"] = True
    report = MarketDataQualityReport.from_payload(system, flow, now=now)
    assert report.is_healthy is False
    assert "flow_orderbook_update_identity_missing_or_invalid" in report.reasons


def test_market_data_quality_blocks_symbol_mismatch_and_naive_clock():
    system, flow, now = payloads()
    flow["symbol"] = "ETHUSDT"
    report = MarketDataQualityReport.from_payload(system, flow, now=now)
    assert "flow_symbol_missing_or_mismatched" in report.reasons

    with pytest.raises(ValueError, match="timezone-aware"):
        MarketDataQualityReport.from_payload(system, flow, now=datetime(2026, 12, 18))


def test_healthy_report_cannot_be_forged_with_missing_source_ages():
    now = datetime.now(UTC)
    with pytest.raises(ValueError, match="incomplete or outside freshness"):
        MarketDataQualityReport(
            symbol="BTCUSDT",
            checked_at=now,
            status="healthy",
            reasons=(),
            candle_status="healthy",
            aggregate_trade_stream_status="healthy",
            orderbook_stream_status="healthy",
            flow_trade_status="fresh",
            flow_orderbook_status="healthy",
            trade_coverage="contiguous_in_sample",
            trade_age_seconds=None,
            trade_heartbeat_age_seconds=1.0,
            book_sample_age_seconds=1.0,
            book_heartbeat_age_seconds=1.0,
        )



@pytest.mark.asyncio
async def test_market_data_evidence_provider_fetches_both_payloads_in_order():
    system, flow, now = payloads()
    calls = []

    async def fetch_system_status():
        calls.append("system")
        return system

    async def fetch_flow_analytics(symbol):
        calls.append(("flow", symbol))
        return flow

    provider = MarketDataEvidenceProvider(
        fetch_system_status=fetch_system_status,
        fetch_flow_analytics=fetch_flow_analytics,
        clock=lambda: now,
    )
    report = await provider.collect()

    assert calls == ["system", ("flow", "BTCUSDT")]
    assert report.is_healthy is True
    assert report.checked_at == now
    assert report.market_observation is not None
    assert report.is_bound_to(report.market_observation)
    assert report.market_observation.venue == "paper"
    assert report.market_observation.symbol == "BTC/USDT"
    assert str(report.market_observation.bid) == "59999"
    assert str(report.market_observation.ask) == "60001"


@pytest.mark.asyncio
async def test_market_data_evidence_provider_blocks_when_either_fetch_fails():
    _, flow, now = payloads()

    async def failed_system_status():
        raise RuntimeError("system status unavailable")

    async def fetch_flow_analytics(symbol):
        assert symbol == "BTCUSDT"
        return flow

    provider = MarketDataEvidenceProvider(
        fetch_system_status=failed_system_status,
        fetch_flow_analytics=fetch_flow_analytics,
        clock=lambda: now,
    )
    report = await provider.collect()

    assert report.is_healthy is False
    assert "system_status_fetch_failed" in report.reasons


@pytest.mark.asyncio
async def test_market_data_evidence_provider_reports_both_fetch_failures():
    now = datetime.now(UTC)

    async def failed_system_status():
        raise RuntimeError("system status unavailable")

    async def failed_flow_analytics(symbol):
        raise RuntimeError("flow analytics unavailable")

    provider = MarketDataEvidenceProvider(
        fetch_system_status=failed_system_status,
        fetch_flow_analytics=failed_flow_analytics,
        clock=lambda: now,
    )
    report = await provider.collect()

    assert report.is_healthy is False
    assert "system_status_fetch_failed" in report.reasons
    assert "flow_analytics_fetch_failed" in report.reasons
    assert report.to_payload()["execution_authorized"] is False



def test_market_data_report_rejects_market_observation_quote_or_identity_mismatch():
    from dataclasses import replace
    from decimal import Decimal

    from bot.models import MarketObservation

    system, flow, now = payloads()
    report = MarketDataQualityReport.from_payload(system, flow, now=now)
    assert report.market_observation is None
    market = MarketObservation(
        venue="paper",
        symbol="BTC/USDT",
        observed_at=report.book_sample_observed_at,
        bid=Decimal("59999"),
        ask=Decimal("60001"),
        metadata={
            "source": "binance_spot_diff_depth",
            "source_id": report.book_sample_source_id,
            "source_provider": report.book_sample_provider,
            "source_market_type": report.book_sample_market_type,
            "source_endpoint_id": report.book_sample_endpoint_id,
            "source_upstream_roots": ",".join(report.book_sample_upstream_roots),
            "source_payload_sha256": report.book_sample_payload_sha256,
            "source_provenance_sha256": report.book_sample_provenance_sha256,
            "source_sequence_id": report.book_sample_sequence_id,
            "source_received_at": report.book_sample_received_at.isoformat(),
            "source_venue": "binance",
            "source_symbol": "BTCUSDT",
            "quote_currency": "USDT",
            "source_update_id": str(report.book_sample_update_id),
            "exchange_event_time": report.book_exchange_event_time.isoformat(),
        },
    )
    bound = report.bind_market_observation(market)
    assert bound.is_bound_to(market)
    changed_observations = [
        replace(market, venue="binance"),
        replace(market, symbol="ETH/USDT"),
        replace(market, observed_at=market.observed_at.replace(microsecond=(market.observed_at.microsecond + 1) % 1000000)),
        replace(market, bid=Decimal("59998")),
        replace(market, ask=Decimal("60002")),
        replace(market, metadata={**market.metadata, "source": "other"}),
        replace(market, metadata={**market.metadata, "source_venue": "other"}),
        replace(market, metadata={**market.metadata, "source_symbol": "ETHUSDT"}),
        replace(market, metadata={**market.metadata, "quote_currency": "USD"}),
        replace(market, metadata={**market.metadata, "source_update_id": "12346"}),
        replace(market, metadata={**market.metadata, "exchange_event_time": "2026-12-18T00:00:00+00:00"}),
    ]
    for changed in changed_observations:
        assert bound.is_bound_to(changed) is False
        with pytest.raises(ValueError, match="does not match"):
            report.bind_market_observation(changed)
    assert bound.is_bound_to(market) is True
    wrong_report_symbol = replace(bound, symbol="ETHUSDT")
    assert wrong_report_symbol.is_bound_to(market) is False
    with pytest.raises(ValueError, match="does not match"):
        wrong_report_symbol.bind_market_observation(market)
    wrong_report_update_id = replace(bound, book_sample_update_id=12346)
    assert wrong_report_update_id.is_bound_to(market) is False
    with pytest.raises(ValueError, match="does not match"):
        wrong_report_update_id.bind_market_observation(market)


def test_market_data_report_blocks_missing_or_untrusted_l2_quote_identity():
    system, flow, now = payloads()
    flow["data"]["source_health"]["orderbook"]["sample"]["source"] = "unknown"
    report = MarketDataQualityReport.from_payload(system, flow, now=now)
    assert report.is_healthy is False
    assert "flow_orderbook_quote_source_untrusted" in report.reasons
