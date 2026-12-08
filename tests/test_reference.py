"""Twelve checks from the build brief. Tests 1–8 use synthetic bars only."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import json

import pandas as pd
import pytest
import yaml

from reference.alerts import dumps_alert
from reference.data import load_csv
from reference.engine import config_from_mapping, run_backtest, write_trades
from reference.alerts import write_alerts
from reference.metrics import summarize
from reference.sessions import is_or_bar

ROOT = Path(__file__).resolve().parents[1]
OR_START = 8 * 60
OR_END = 8 * 60 + 30


def _cfg(**overrides):
    raw = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
    raw.update(overrides)
    return config_from_mapping(raw)


def _frame(day: str, overrides: dict, end_hour: int = 17, default=(0.6500, 0.6504, 0.6496, 0.6500)):
    start = pd.Timestamp(f"{day} 00:00:00", tz="UTC")
    end = pd.Timestamp(f"{day} {end_hour:02d}:00:00", tz="UTC")
    times = pd.date_range(start, end, freq="5min", inclusive="left")
    rows = []
    for stamp in times:
        key = stamp.strftime("%H:%M")
        op, hi, lo, cl = overrides.get(key, default)
        rows.append((stamp, op, hi, lo, cl, 1))
    frame = pd.DataFrame(rows, columns=["time", "open", "high", "low", "close", "tick_volume"])
    return frame


def _or_overrides(highs=None, lows=None):
    """Six OR bars. Default range is 0.6490–0.6510."""
    minutes = ["08:00", "08:05", "08:10", "08:15", "08:20", "08:25"]
    highs = highs or [0.6510, 0.6506, 0.6504, 0.6505, 0.6503, 0.6502]
    lows = lows or [0.6496, 0.6494, 0.6490, 0.6495, 0.6493, 0.6492]
    out = {}
    for minute, hi, lo in zip(minutes, highs, lows):
        out[minute] = (0.6500, hi, lo, 0.6500)
    return out


@pytest.fixture(scope="module")
def real_bundle():
    cfg = _cfg()
    frame, info = load_csv(ROOT / "data" / "AUDUSD_M5.csv")
    result = run_backtest(frame, cfg)
    return cfg, frame, info, result


def test_opening_range():
    overrides = _or_overrides()
    overrides["07:55"] = (0.6500, 0.9000, 0.1000, 0.6500)
    overrides["08:30"] = (0.6500, 0.8000, 0.2000, 0.6500)
    result = run_backtest(_frame("2024-01-10", overrides), _cfg(min_range_atr=0.0, max_range_atr=100.0))
    day = result.days.iloc[0]
    assert day["or_high"] == pytest.approx(0.6510)
    assert day["or_low"] == pytest.approx(0.6490)
    assert day["or_high"] < 0.8000
    assert day["or_low"] > 0.2000


def test_dst_winter_summer():
    winter = [datetime(2024, 1, 10, 8, minute, tzinfo=timezone.utc) for minute in (0, 5, 10, 15, 20, 25)]
    summer = [datetime(2024, 7, 10, 7, minute, tzinfo=timezone.utc) for minute in (0, 5, 10, 15, 20, 25)]
    for stamp in winter + summer:
        assert is_or_bar(stamp, "Europe/London", OR_START, OR_END)
    assert not is_or_bar(datetime(2024, 1, 10, 7, 55, tzinfo=timezone.utc), "Europe/London", OR_START, OR_END)
    assert not is_or_bar(datetime(2024, 1, 10, 8, 30, tzinfo=timezone.utc), "Europe/London", OR_START, OR_END)
    assert not is_or_bar(datetime(2024, 7, 10, 6, 55, tzinfo=timezone.utc), "Europe/London", OR_START, OR_END)
    assert not is_or_bar(datetime(2024, 7, 10, 7, 30, tzinfo=timezone.utc), "Europe/London", OR_START, OR_END)
    assert not is_or_bar(datetime(2024, 7, 10, 8, 0, tzinfo=timezone.utc), "Europe/London", OR_START, OR_END)


def test_range_filter():
    wide = (0.6500, 0.6510, 0.6490, 0.6500)
    small_or = {minute: (0.6500, 0.6501, 0.6499, 0.6500) for minute in ("08:00", "08:05", "08:10", "08:15", "08:20", "08:25")}
    small = run_backtest(_frame("2024-01-10", small_or, default=wide), _cfg())
    assert small.trades.empty
    assert small.days.iloc[0]["status"] == "skipped_range_filter"

    large_or = _or_overrides()
    large_or["08:00"] = (0.6500, 0.6700, 0.6300, 0.6500)
    large = run_backtest(_frame("2024-01-11", large_or, default=wide), _cfg())
    assert large.trades.empty
    assert large.days.iloc[0]["status"] == "skipped_range_filter"


def test_oco_one_trade_per_day():
    overrides = _or_overrides()
    overrides["08:30"] = (0.6505, 0.6515, 0.6502, 0.6510)
    overrides["09:00"] = (0.6510, 0.6512, 0.6485, 0.6495)
    overrides["10:00"] = (0.6510, 0.6525, 0.6505, 0.6520)
    overrides["11:00"] = (0.6500, 0.6504, 0.6480, 0.6490)
    result = run_backtest(_frame("2024-01-10", overrides), _cfg(min_range_atr=0.0, max_range_atr=100.0))
    assert len(result.trades) == 1
    trade = result.trades.iloc[0]
    assert trade["side"] == "long"
    assert trade["exit_reason"] == "sl"
    assert result.days.iloc[0]["status"] == "traded"


def test_both_sides_ambiguous():
    overrides = _or_overrides()
    overrides["08:30"] = (0.6500, 0.6520, 0.6480, 0.6500)
    result = run_backtest(_frame("2024-01-10", overrides), _cfg(min_range_atr=0.0, max_range_atr=100.0))
    assert result.trades.empty
    assert result.days.iloc[0]["status"] == "ambiguous_both_sides"


def test_gap_entry():
    overrides = _or_overrides()
    overrides["08:30"] = (0.6530, 0.6534, 0.6522, 0.6531)
    cfg = _cfg(min_range_atr=0.0, max_range_atr=100.0)
    result = run_backtest(_frame("2024-01-10", overrides), cfg)
    assert len(result.trades) == 1
    trade = result.trades.iloc[0]
    assert trade["side"] == "long"
    assert trade["entry_level"] == pytest.approx(0.6510)
    assert trade["entry_price"] == pytest.approx(0.6530 + cfg.cost())
    assert trade["entry_price"] != pytest.approx(0.6510 + cfg.cost())
    assert pd.Timestamp(trade["entry_time"]) == pd.Timestamp("2024-01-10 08:30:00", tz="UTC")


def test_stop_priority_same_bar():
    overrides = _or_overrides()
    overrides["08:30"] = (0.6505, 0.6515, 0.6502, 0.6510)
    overrides["08:35"] = (0.6510, 0.6560, 0.6480, 0.6500)
    result = run_backtest(_frame("2024-01-10", overrides), _cfg(min_range_atr=0.0, max_range_atr=100.0))
    assert len(result.trades) == 1
    assert result.trades.iloc[0]["exit_reason"] == "sl"
    assert pd.Timestamp(result.trades.iloc[0]["exit_time"]) == pd.Timestamp("2024-01-10 08:35:00", tz="UTC")


def test_time_exit_and_cancel():
    cfg = _cfg(min_range_atr=0.0, max_range_atr=100.0)
    held = _or_overrides()
    held["08:30"] = (0.6505, 0.6515, 0.6502, 0.6510)
    held["16:30"] = (0.6502, 0.6504, 0.6500, 0.6501)
    held_result = run_backtest(_frame("2024-01-10", held), cfg)
    assert len(held_result.trades) == 1
    trade = held_result.trades.iloc[0]
    assert trade["exit_reason"] == "time_exit"
    assert pd.Timestamp(trade["exit_time"]) == pd.Timestamp("2024-01-10 16:30:00", tz="UTC")
    assert trade["exit_price"] == pytest.approx(0.6502 - cfg.cost())

    quiet = _or_overrides()
    quiet["12:00"] = (0.6505, 0.6530, 0.6502, 0.6520)
    quiet_result = run_backtest(_frame("2024-01-11", quiet, end_hour=13), cfg)
    assert quiet_result.trades.empty
    assert quiet_result.days.iloc[0]["status"] == "no_breakout"


def test_no_lookahead(real_bundle):
    cfg, frame, _info, full = real_bundle
    cut = pd.Timestamp("2024-06-01 00:00:00", tz="UTC")
    truncated = frame.loc[frame["time"] < cut].reset_index(drop=True)
    part = run_backtest(truncated, cfg)
    before = full.trades.loc[full.trades["exit_time"] < cut].reset_index(drop=True)
    assert len(before) > 0
    matched = part.trades.merge(before, on="entry_time", suffixes=("_cut", "_full"))
    assert len(matched) == len(before)
    for column in ("side", "entry_level", "entry_price", "sl", "tp", "exit_time", "exit_price", "exit_reason", "r_multiple"):
        left = matched[f"{column}_cut"]
        right = matched[f"{column}_full"]
        if column in ("side", "exit_reason"):
            assert left.tolist() == right.tolist()
        elif column == "exit_time":
            assert list(pd.to_datetime(left)) == list(pd.to_datetime(right))
        else:
            assert left.astype(float).tolist() == pytest.approx(right.astype(float).tolist())


def test_costs_reduce_net_r(real_bundle):
    cfg, frame, _info, full = real_bundle
    free_cfg = _cfg(spread_pips=0.0, slippage_pips=0.0)
    free = run_backtest(frame, free_cfg)
    base = summarize(full.trades, full.days, cfg)["all"]["net_r"]
    zero = summarize(free.trades, free.days, free_cfg)["all"]["net_r"]
    assert len(full.trades) > 0
    assert base < zero


def test_alerts_json(real_bundle):
    cfg, _frame, _info, result = real_bundle
    assert len(result.alerts) == 2 * len(result.trades)
    entries = [item for item in result.alerts if item["event"] == "entry"]
    exits = [item for item in result.alerts if item["event"] == "exit"]
    assert len(entries) == len(result.trades)
    assert len(exits) == len(result.trades)
    entry_keys = {"script", "event", "ticker", "tf", "side", "price", "sl", "tp", "london_day"}
    exit_keys = {"script", "event", "ticker", "tf", "side", "price", "reason", "london_day"}
    for message in entries:
        assert set(message) == entry_keys
        assert message["script"] == "London ORB Strategy"
        assert message["ticker"] == cfg.symbol
        assert message["tf"] == "5"
        assert message["side"] in ("BUY", "SELL")
        parsed = json.loads(dumps_alert(message))
        assert set(parsed) == entry_keys
    for message in exits:
        assert set(message) == exit_keys
        assert message["reason"] in ("sl", "tp", "time_exit", "end_of_data")
        parsed = json.loads(dumps_alert(message))
        assert set(parsed) == exit_keys
        assert parsed["reason"] == message["reason"]


def test_determinism(tmp_path, real_bundle):
    cfg, frame, _info, result = real_bundle
    again = run_backtest(frame, cfg)
    left = tmp_path / "a"
    right = tmp_path / "b"
    left.mkdir()
    right.mkdir()
    write_trades(left / "trades.csv", result.trades)
    write_trades(right / "trades.csv", again.trades)
    write_alerts(str(left / "alerts.jsonl"), result.alerts)
    write_alerts(str(right / "alerts.jsonl"), again.alerts)
    assert (left / "trades.csv").read_bytes() == (right / "trades.csv").read_bytes()
    assert (left / "alerts.jsonl").read_bytes() == (right / "alerts.jsonl").read_bytes()
