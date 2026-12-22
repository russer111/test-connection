"""Explicit test-only market evidence fixtures for non-Binance quote currencies.

These helpers model an already-validated USD L2 source for downstream paper
accounting tests. Production Binance binding remains strict and is tested
separately in test_market_data_quality.py.
"""
from dataclasses import replace

from bot.market_data_quality import MarketDataQualityReport
from bot.models import MarketObservation


class TestOnlyTrustedMarketDataReport(MarketDataQualityReport):
    """Test double for a separately validated non-Binance market-data source."""

    __test__ = False

    def __post_init__(self) -> None:
        # This subclass is an explicit test-only trust boundary for non-Binance
        # downstream accounting tests; production reports retain strict checks.
        if self.checked_at.tzinfo is None or self.checked_at.utcoffset() is None:
            raise ValueError("test report checked_at must be timezone-aware")
        if self.status not in {"healthy", "blocked"}:
            raise ValueError("invalid test report status")

    def is_bound_to(self, market: MarketObservation | None) -> bool:
        if not isinstance(market, MarketObservation) or self.market_observation is None:
            return False
        try:
            fingerprint = self._observation_fingerprint(market)
            return (
                self.market_observation_fingerprint == fingerprint
                and self._observation_fingerprint(self.market_observation) == fingerprint
            )
        except (AttributeError, TypeError, ValueError):
            return False


def bind_test_market_observation(
    report: TestOnlyTrustedMarketDataReport,
    market: MarketObservation,
) -> TestOnlyTrustedMarketDataReport:
    """Bind the exact test fixture without weakening production source checks."""
    if not isinstance(report, TestOnlyTrustedMarketDataReport):
        raise TypeError("test report must be TestOnlyTrustedMarketDataReport")
    if not isinstance(market, MarketObservation):
        raise TypeError("market must be MarketObservation")
    return replace(
        report,
        market_observation=market,
        market_observation_fingerprint=report._observation_fingerprint(market),
    )
