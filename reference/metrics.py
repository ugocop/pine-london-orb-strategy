"""Trade and day metrics for the full sample and for the fixed IS/OOS split."""

from __future__ import annotations

import math
from datetime import date

import pandas as pd

from reference.engine import Config

EXIT_REASONS = ("sl", "tp", "time_exit", "end_of_data")
DAY_STATUSES = (
    "traded",
    "no_breakout",
    "skipped_range_filter",
    "skipped_incomplete_or",
    "ambiguous_both_sides",
)


def _finite(value: float | None, digits: int = 6):
    if value is None or (isinstance(value, float) and (math.isnan(value) or math.isinf(value))):
        return None
    return round(float(value), digits)


def _curve(r_values: list[float], start_equity: float, risk_percent: float) -> tuple[list[float], float]:
    equity = float(start_equity)
    peak = equity
    max_dd = 0.0
    curve = [equity]
    for r_mult in r_values:
        equity = equity * (1.0 + r_mult * risk_percent / 100.0)
        curve.append(equity)
        if equity > peak:
            peak = equity
        if peak > 0:
            drawdown = (peak - equity) / peak * 100.0
            if drawdown > max_dd:
                max_dd = drawdown
    return curve, max_dd


def _block(trades: pd.DataFrame, days: pd.DataFrame, start_equity: float, risk_percent: float) -> dict:
    r_values = [float(value) for value in trades["r_multiple"].tolist()] if len(trades) else []
    wins = sum(1 for value in r_values if value > 0)
    losses = sum(1 for value in r_values if value < 0)
    positive = sum(value for value in r_values if value > 0)
    negative = sum(value for value in r_values if value < 0)
    if not r_values:
        win_rate = None
        profit_factor = None
        average_r = None
        net_r = 0.0
    else:
        win_rate = wins / len(r_values)
        average_r = sum(r_values) / len(r_values)
        net_r = sum(r_values)
        if negative < 0:
            profit_factor = positive / abs(negative)
        elif positive > 0:
            profit_factor = None
        else:
            profit_factor = 0.0
    curve, max_dd = _curve(r_values, start_equity, risk_percent)
    reasons = {name: 0 for name in EXIT_REASONS}
    if len(trades):
        for reason, count in trades["exit_reason"].value_counts().items():
            reasons[str(reason)] = int(count)
    statuses = {name: 0 for name in DAY_STATUSES}
    if len(days):
        for status, count in days["status"].value_counts().items():
            statuses[str(status)] = int(count)
    return {
        "london_days": int(len(days)),
        "days_traded": int(statuses["traded"]),
        "trades": int(len(trades)),
        "wins": int(wins),
        "losses": int(losses),
        "win_rate": _finite(win_rate, 6),
        "profit_factor": _finite(profit_factor, 6),
        "average_r": _finite(average_r, 6),
        "net_r": _finite(net_r, 6),
        "max_drawdown_pct": _finite(max_dd, 4),
        "final_equity": _finite(curve[-1], 2),
        "exit_reasons": reasons,
        "day_statuses": statuses,
    }


def _day_key(value) -> date:
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


def summarize(trades: pd.DataFrame, days: pd.DataFrame, cfg: Config) -> dict:
    split_day = cfg.split_day
    assert split_day is not None
    if len(days):
        day_sample = days["london_day"].map(lambda value: "IS" if _day_key(value) < split_day else "OOS")
    else:
        day_sample = pd.Series(dtype=str)
    blocks = {}
    for name, trade_mask, day_mask in (
        ("all", slice(None), slice(None)),
        ("is", trades["sample"] == "IS" if len(trades) else slice(None), day_sample == "IS" if len(days) else slice(None)),
        ("oos", trades["sample"] == "OOS" if len(trades) else slice(None), day_sample == "OOS" if len(days) else slice(None)),
    ):
        trade_part = trades if name == "all" else (trades.loc[trade_mask] if len(trades) else trades)
        day_part = days if name == "all" else (days.loc[day_mask] if len(days) else days)
        blocks[name] = _block(trade_part, day_part, cfg.start_equity, cfg.risk_percent)
    return blocks


def equity_path(trades: pd.DataFrame, start_equity: float, risk_percent: float) -> tuple[list, list[float], list[float]]:
    """Equity and drawdown after each closed trade, prefixed by the starting equity."""
    r_values = [float(value) for value in trades["r_multiple"].tolist()] if len(trades) else []
    curve, _ = _curve(r_values, start_equity, risk_percent)
    drawdown = []
    peak = curve[0]
    for equity in curve:
        if equity > peak:
            peak = equity
        drawdown.append(0.0 if peak <= 0 else (equity - peak) / peak * 100.0)
    if len(trades):
        stamps = [pd.Timestamp(trades["entry_time"].iloc[0])] + [pd.Timestamp(value) for value in trades["exit_time"].tolist()]
    else:
        stamps = []
    return stamps, curve if stamps else [], drawdown if stamps else []
