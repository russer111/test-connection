from datetime import UTC, datetime, timedelta

import pytest

from bot.historical_research import analyze_price_history


def _observations(count=240):
    start = datetime(2026, 1, 1, tzinfo=UTC)
    return [
        {"timestamp": start + timedelta(minutes=index), "close": 100 + index * 0.1}
        for index in range(count)
    ]


def test_history_report_uses_chronological_holdout_and_never_changes_live_gate():
    report = analyze_price_history(
        _observations(), horizons=(1, 5), expected_interval_seconds=60
    )
    one_minute = report["horizons"]["1"]
    assert report["research_only"] is True
    assert report["live_risk_gate_changed"] is False
    assert report["execution_authorized"] is False
    assert one_minute["sample_count"] == 239
    assert one_minute["train_sample_count"] + one_minute["holdout_sample_count"] == 239
    assert one_minute["calibration_status"] == "research_only"
    assert one_minute["research_p99_threshold_pct"] is not None


def test_history_report_excludes_returns_crossing_missing_candle_buckets():
    rows = _observations(12)
    rows[6:] = [
        {"timestamp": row["timestamp"] + timedelta(minutes=5), "close": row["close"]}
        for row in rows[6:]
    ]
    report = analyze_price_history(
        rows, horizons=(1,), expected_interval_seconds=60, min_calibration_samples=2
    )
    assert report["horizons"]["1"]["sample_count"] == 10


def test_history_report_marks_small_samples_uncalibrated():
    report = analyze_price_history(_observations(20), horizons=(1,), min_calibration_samples=100)
    item = report["horizons"]["1"]
    assert item["calibration_status"] == "insufficient_samples"
    assert item["research_p99_threshold_pct"] is None
    assert item["live_threshold_updated"] is False


def test_history_report_rejects_duplicate_timestamps_and_nonpositive_prices():
    rows = _observations(3)
    with pytest.raises(ValueError, match="duplicate"):
        analyze_price_history(rows + [rows[0]], horizons=(1,))
    with pytest.raises(ValueError, match="positive"):
        analyze_price_history([{"timestamp": rows[0]["timestamp"], "close": 0}], horizons=(1,))


def test_history_report_validates_horizons_and_train_split():
    with pytest.raises(ValueError, match="horizons"):
        analyze_price_history(_observations(), horizons=(0,))
    with pytest.raises(ValueError, match="train_fraction"):
        analyze_price_history(_observations(), train_fraction=1)
