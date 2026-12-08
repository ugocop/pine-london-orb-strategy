"""One forward pass over M5 bars. Per-day state is explicit. No lookahead."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import pandas as pd
import yaml

from reference.alerts import entry_alert, exit_alert
from reference.indicators import wilder_atr
from reference.sessions import parse_hhmm


class ConfigError(Exception):
    pass


@dataclass
class Config:
    data_path: str = "data/AUDUSD_M5.csv"
    symbol: str = "AUDUSD"
    timeframe: str = "M5"
    pip_size: float = 0.0001
    session_tz: str = "Europe/London"
    or_start: str = "08:00"
    or_end: str = "08:30"
    trade_window_end: str = "12:00"
    time_exit: str = "16:30"
    atr_period: int = 14
    min_range_atr: float = 0.5
    max_range_atr: float = 3.0
    rr: float = 1.5
    allow_long: bool = True
    allow_short: bool = True
    spread_pips: float = 0.8
    slippage_pips: float = 0.2
    start_equity: float = 10000.0
    risk_percent: float = 0.5
    split_date: str = "2024-01-01"
    output_dir: str = "outputs"

    or_start_min: int = 8 * 60
    or_end_min: int = 8 * 60 + 30
    trade_window_end_min: int = 12 * 60
    time_exit_min: int = 16 * 60 + 30
    bar_minutes: int = 5
    split_ts: datetime | None = None
    split_day: date | None = None

    def cost(self) -> float:
        return (self.spread_pips + self.slippage_pips) * self.pip_size

    def tf_alert(self) -> str:
        label = str(self.timeframe).upper()
        if label.startswith("M") and label[1:].isdigit():
            return str(int(label[1:]))
        return str(self.timeframe)


def _as_bool(value, key: str) -> bool:
    if isinstance(value, bool):
        return value
    raise ConfigError(f"{key} must be true or false.")


def _as_int(value, key: str) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ConfigError(f"{key} must be an integer.")
    if int(value) != float(value):
        raise ConfigError(f"{key} must be an integer.")
    return int(value)


def _as_float(value, key: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ConfigError(f"{key} must be a number.")
    return float(value)


def load_config(path: str | Path, split_override: str | None = None) -> Config:
    file_path = Path(path)
    if not file_path.is_file():
        raise ConfigError(f"Config file not found: {file_path}")
    try:
        raw = yaml.safe_load(file_path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        raise ConfigError(f"Could not read config: {exc}") from exc
    if not isinstance(raw, dict):
        raise ConfigError("Config must be a YAML mapping.")
    if split_override:
        raw = dict(raw)
        raw["split_date"] = split_override
    return config_from_mapping(raw)


def config_from_mapping(raw: dict) -> Config:
    cfg = Config()
    for key in (
        "data_path",
        "symbol",
        "timeframe",
        "pip_size",
        "session_tz",
        "or_start",
        "or_end",
        "trade_window_end",
        "time_exit",
        "atr_period",
        "min_range_atr",
        "max_range_atr",
        "rr",
        "allow_long",
        "allow_short",
        "spread_pips",
        "slippage_pips",
        "start_equity",
        "risk_percent",
        "split_date",
        "output_dir",
    ):
        if key not in raw or raw[key] is None:
            raise ConfigError(f"Config is missing {key}.")
    cfg.data_path = str(raw["data_path"])
    cfg.symbol = str(raw["symbol"])
    cfg.timeframe = str(raw["timeframe"])
    cfg.session_tz = str(raw["session_tz"])
    cfg.or_start = str(raw["or_start"])
    cfg.or_end = str(raw["or_end"])
    cfg.trade_window_end = str(raw["trade_window_end"])
    cfg.time_exit = str(raw["time_exit"])
    cfg.output_dir = str(raw["output_dir"])
    cfg.pip_size = _as_float(raw["pip_size"], "pip_size")
    cfg.atr_period = _as_int(raw["atr_period"], "atr_period")
    cfg.min_range_atr = _as_float(raw["min_range_atr"], "min_range_atr")
    cfg.max_range_atr = _as_float(raw["max_range_atr"], "max_range_atr")
    cfg.rr = _as_float(raw["rr"], "rr")
    cfg.allow_long = _as_bool(raw["allow_long"], "allow_long")
    cfg.allow_short = _as_bool(raw["allow_short"], "allow_short")
    cfg.spread_pips = _as_float(raw["spread_pips"], "spread_pips")
    cfg.slippage_pips = _as_float(raw["slippage_pips"], "slippage_pips")
    cfg.start_equity = _as_float(raw["start_equity"], "start_equity")
    cfg.risk_percent = _as_float(raw["risk_percent"], "risk_percent")
    split_raw = raw["split_date"]
    if hasattr(split_raw, "isoformat") and not isinstance(split_raw, str):
        cfg.split_date = split_raw.isoformat()[:10]
    else:
        cfg.split_date = str(split_raw)[:10]
    _validate(cfg)
    return cfg


def _validate(cfg: Config) -> None:
    if cfg.atr_period <= 0:
        raise ConfigError("atr_period must be greater than 0.")
    try:
        cfg.or_start_min = parse_hhmm(cfg.or_start)
        cfg.or_end_min = parse_hhmm(cfg.or_end)
        cfg.trade_window_end_min = parse_hhmm(cfg.trade_window_end)
        cfg.time_exit_min = parse_hhmm(cfg.time_exit)
    except ValueError as exc:
        raise ConfigError(str(exc)) from exc
    if not (cfg.or_start_min < cfg.or_end_min <= cfg.trade_window_end_min < cfg.time_exit_min):
        raise ConfigError(
            "Session times must satisfy or_start < or_end <= trade_window_end < time_exit."
        )
    if not (0 <= cfg.min_range_atr < cfg.max_range_atr):
        raise ConfigError("Range filter must satisfy 0 <= min_range_atr < max_range_atr.")
    if cfg.rr <= 0:
        raise ConfigError("rr must be greater than 0.")
    if cfg.spread_pips < 0 or cfg.slippage_pips < 0 or cfg.pip_size <= 0:
        raise ConfigError("pip_size must be > 0 and spread_pips and slippage_pips must be >= 0.")
    if not (0 < cfg.risk_percent <= 5):
        raise ConfigError("risk_percent must be in (0, 5].")
    if cfg.start_equity <= 0:
        raise ConfigError("start_equity must be greater than 0.")
    try:
        ZoneInfo(cfg.session_tz)
    except ZoneInfoNotFoundError as exc:
        raise ConfigError(f"session_tz is not a valid IANA timezone: {cfg.session_tz}") from exc
    label = cfg.timeframe.upper()
    if not (label.startswith("M") and label[1:].isdigit() and int(label[1:]) > 0):
        raise ConfigError("timeframe must look like M5.")
    cfg.bar_minutes = int(label[1:])
    try:
        split_day = date.fromisoformat(cfg.split_date)
    except ValueError as exc:
        raise ConfigError(f"split_date must be YYYY-MM-DD, got {cfg.split_date!r}.") from exc
    cfg.split_day = split_day
    cfg.split_ts = datetime(split_day.year, split_day.month, split_day.day, tzinfo=timezone.utc)


def with_overrides(cfg: Config, **changes) -> Config:
    """Copy a validated config and re-validate. Used by tests."""
    raw = {
        "data_path": cfg.data_path,
        "symbol": cfg.symbol,
        "timeframe": cfg.timeframe,
        "pip_size": cfg.pip_size,
        "session_tz": cfg.session_tz,
        "or_start": cfg.or_start,
        "or_end": cfg.or_end,
        "trade_window_end": cfg.trade_window_end,
        "time_exit": cfg.time_exit,
        "atr_period": cfg.atr_period,
        "min_range_atr": cfg.min_range_atr,
        "max_range_atr": cfg.max_range_atr,
        "rr": cfg.rr,
        "allow_long": cfg.allow_long,
        "allow_short": cfg.allow_short,
        "spread_pips": cfg.spread_pips,
        "slippage_pips": cfg.slippage_pips,
        "start_equity": cfg.start_equity,
        "risk_percent": cfg.risk_percent,
        "split_date": cfg.split_date,
        "output_dir": cfg.output_dir,
    }
    raw.update(changes)
    return config_from_mapping(raw)


@dataclass
class BacktestResult:
    trades: pd.DataFrame
    days: pd.DataFrame
    alerts: list[dict]


TRADE_COLUMNS = [
    "trade_id",
    "london_day",
    "side",
    "entry_time",
    "entry_level",
    "entry_price",
    "sl",
    "tp",
    "exit_time",
    "exit_price",
    "exit_reason",
    "bars_held",
    "r_multiple",
    "equity_after",
    "sample",
]

DAY_COLUMNS = [
    "london_day",
    "or_high",
    "or_low",
    "or_size",
    "atr_at_or_end",
    "status",
]


def _blank_day(london_day: date) -> dict:
    return {
        "london_day": london_day,
        "or_high": None,
        "or_low": None,
        "or_size": None,
        "atr_at_or_end": None,
        "status": None,
    }


def run_backtest(frame: pd.DataFrame, cfg: Config) -> BacktestResult:
    data = frame.reset_index(drop=True)
    n = len(data)
    if n == 0:
        return BacktestResult(_empty_trades(), _empty_days(), [])

    opens = data["open"].astype(float).tolist()
    highs = data["high"].astype(float).tolist()
    lows = data["low"].astype(float).tolist()
    closes = data["close"].astype(float).tolist()
    times = list(data["time"])
    local = data["time"].dt.tz_convert(cfg.session_tz)
    minutes = (local.dt.hour * 60 + local.dt.minute).astype(int).tolist()
    london_days = list(local.dt.date)
    atr = wilder_atr(highs, lows, closes, cfg.atr_period)

    expected = list(range(cfg.or_start_min, cfg.or_end_min, cfg.bar_minutes))
    expected_set = set(expected)
    last_or_minute = expected[-1]
    cost = cfg.cost()
    split_ts = cfg.split_ts

    trades: list[dict] = []
    days: list[dict] = []
    alerts: list[dict] = []
    equity = float(cfg.start_equity)

    cur_day: date | None = None
    dayrec: dict | None = None
    or_map: dict[int, int] = {}
    phase = "collect"
    pending_long = False
    pending_short = False
    or_high = or_low = or_size = None
    pos: dict | None = None

    def finish_day() -> None:
        nonlocal dayrec
        if dayrec is None:
            return
        if dayrec["status"] is None:
            dayrec["status"] = "no_breakout" if phase == "orders" else "skipped_incomplete_or"
        days.append(dayrec)
        dayrec = None

    def sample_of(entry_time) -> str:
        stamp = entry_time if getattr(entry_time, "tzinfo", None) else entry_time.tz_localize("UTC")
        return "IS" if stamp < split_ts else "OOS"

    def close_pos(exit_index: int, raw_exit: float, reason: str) -> None:
        nonlocal pos, equity, phase
        assert pos is not None
        side = pos["side"]
        if side == "long":
            entry_adj = pos["raw_entry"] + cost
            exit_adj = raw_exit - cost
            signed = exit_adj - entry_adj
            side_name = "long"
            alert_side = "BUY"
        else:
            entry_adj = pos["raw_entry"] - cost
            exit_adj = raw_exit + cost
            signed = entry_adj - exit_adj
            side_name = "short"
            alert_side = "SELL"
        r_mult = signed / pos["initial_risk"]
        equity = equity * (1.0 + r_mult * cfg.risk_percent / 100.0)
        london_day = pos["london_day"]
        alerts.append(
            exit_alert(
                cfg.symbol,
                cfg.tf_alert(),
                alert_side,
                raw_exit,
                reason,
                london_day.isoformat(),
            )
        )
        trades.append(
            {
                "trade_id": len(trades) + 1,
                "london_day": london_day,
                "side": side_name,
                "entry_time": pos["entry_time"],
                "entry_level": pos["entry_level"],
                "entry_price": entry_adj,
                "sl": pos["sl"],
                "tp": pos["tp"],
                "exit_time": times[exit_index],
                "exit_price": exit_adj,
                "exit_reason": reason,
                "bars_held": exit_index - pos["entry_index"],
                "r_multiple": r_mult,
                "equity_after": equity,
                "sample": sample_of(pos["entry_time"]),
            }
        )
        pos = None
        phase = "done"

    def exit_signal(index: int, position: dict, london_day: date) -> tuple[str | None, float | None]:
        minute = minutes[index]
        if minute >= cfg.time_exit_min or london_day > position["london_day"]:
            return "time_exit", opens[index]
        if position["side"] == "long":
            if lows[index] <= position["sl"]:
                raw = opens[index] if opens[index] <= position["sl"] else position["sl"]
                return "sl", raw
            if highs[index] >= position["tp"]:
                raw = opens[index] if opens[index] >= position["tp"] else position["tp"]
                return "tp", raw
        else:
            if highs[index] >= position["sl"]:
                raw = opens[index] if opens[index] >= position["sl"] else position["sl"]
                return "sl", raw
            if lows[index] <= position["tp"]:
                raw = opens[index] if opens[index] <= position["tp"] else position["tp"]
                return "tp", raw
        return None, None

    def arm_orders() -> None:
        nonlocal phase, pending_long, pending_short, or_high, or_low, or_size
        assert dayrec is not None
        last_index = or_map[last_or_minute]
        or_high = max(highs[or_map[minute]] for minute in expected)
        or_low = min(lows[or_map[minute]] for minute in expected)
        or_size = or_high - or_low
        atr_value = atr[last_index]
        dayrec["or_high"] = or_high
        dayrec["or_low"] = or_low
        dayrec["or_size"] = or_size
        dayrec["atr_at_or_end"] = None if atr_value != atr_value else atr_value
        atr_ok = atr_value == atr_value and atr_value > 0 and or_size > 0
        in_band = atr_ok and (cfg.min_range_atr * atr_value <= or_size <= cfg.max_range_atr * atr_value)
        if not in_band:
            dayrec["status"] = "skipped_range_filter"
            phase = "done"
            return
        pending_long = bool(cfg.allow_long)
        pending_short = bool(cfg.allow_short)
        if not pending_long and not pending_short:
            dayrec["status"] = "no_breakout"
            phase = "done"
            return
        phase = "orders"

    def open_from_bar(index: int, side: str) -> None:
        nonlocal pos, phase, pending_long, pending_short
        assert dayrec is not None and or_high is not None and or_low is not None and or_size is not None
        if side == "long":
            raw_entry = opens[index] if opens[index] > or_high else or_high
            sl = or_low
            tp = or_high + cfg.rr * or_size
            alert_side = "BUY"
        else:
            raw_entry = opens[index] if opens[index] < or_low else or_low
            sl = or_high
            tp = or_low - cfg.rr * or_size
            alert_side = "SELL"
        london_day = london_days[index]
        pos = {
            "side": side,
            "raw_entry": raw_entry,
            "entry_level": or_high if side == "long" else or_low,
            "entry_time": times[index],
            "entry_index": index,
            "sl": sl,
            "tp": tp,
            "initial_risk": or_size,
            "london_day": london_day,
        }
        alerts.append(
            entry_alert(
                cfg.symbol,
                cfg.tf_alert(),
                alert_side,
                raw_entry,
                sl,
                tp,
                london_day.isoformat(),
            )
        )
        dayrec["status"] = "traded"
        pending_long = False
        pending_short = False
        phase = "in_position"
        reason, raw_exit = exit_signal(index, pos, london_day)
        if reason is not None and raw_exit is not None:
            close_pos(index, raw_exit, reason)

    for index in range(n):
        london_day = london_days[index]
        minute = minutes[index]
        if london_day != cur_day:
            finish_day()
            cur_day = london_day
            dayrec = _blank_day(london_day)
            or_map = {}
            pending_long = False
            pending_short = False
            or_high = or_low = or_size = None
            phase = "done" if pos is not None else "collect"

        if pos is not None:
            reason, raw_exit = exit_signal(index, pos, london_day)
            if reason is not None and raw_exit is not None:
                close_pos(index, raw_exit, reason)
                if dayrec is not None and dayrec["status"] is None:
                    dayrec["status"] = "no_breakout"
            else:
                continue

        if phase == "done" or phase == "in_position":
            continue

        if phase == "collect" and cfg.or_start_min <= minute < cfg.or_end_min:
            or_map[minute] = index
            if minute == last_or_minute and set(or_map) == expected_set:
                arm_orders()
            continue

        if phase == "collect" and minute >= cfg.or_end_min:
            if set(or_map) == expected_set:
                arm_orders()
            else:
                assert dayrec is not None
                dayrec["status"] = "skipped_incomplete_or"
                phase = "done"
            if phase != "orders":
                continue

        if phase == "orders" and cfg.or_end_min <= minute < cfg.trade_window_end_min:
            assert or_high is not None and or_low is not None
            buy_hit = pending_long and highs[index] >= or_high
            sell_hit = pending_short and lows[index] <= or_low
            if buy_hit and sell_hit:
                assert dayrec is not None
                dayrec["status"] = "ambiguous_both_sides"
                phase = "done"
                pending_long = False
                pending_short = False
                continue
            if buy_hit or sell_hit:
                open_from_bar(index, "long" if buy_hit else "short")
                continue
            continue

        if phase == "orders" and minute >= cfg.trade_window_end_min:
            pending_long = False
            pending_short = False
            assert dayrec is not None
            dayrec["status"] = "no_breakout"
            phase = "done"

    if pos is not None:
        close_pos(n - 1, closes[n - 1], "end_of_data")
        if dayrec is not None and dayrec["status"] is None:
            dayrec["status"] = "traded"
    finish_day()

    return BacktestResult(_trades_frame(trades), _days_frame(days), alerts)


def _empty_trades() -> pd.DataFrame:
    return pd.DataFrame(columns=TRADE_COLUMNS)


def _empty_days() -> pd.DataFrame:
    return pd.DataFrame(columns=DAY_COLUMNS)


def _trades_frame(rows: list[dict]) -> pd.DataFrame:
    if not rows:
        return _empty_trades()
    return pd.DataFrame(rows, columns=TRADE_COLUMNS)


def _days_frame(rows: list[dict]) -> pd.DataFrame:
    if not rows:
        return _empty_days()
    return pd.DataFrame(rows, columns=DAY_COLUMNS)


def fmt_ts(value) -> str:
    stamp = pd.Timestamp(value)
    if stamp.tzinfo is None:
        stamp = stamp.tz_localize("UTC")
    else:
        stamp = stamp.tz_convert("UTC")
    return stamp.strftime("%Y-%m-%d %H:%M:%S")


def write_trades(path: Path, trades: pd.DataFrame) -> None:
    frame = trades.copy()
    if len(frame):
        frame["london_day"] = frame["london_day"].map(lambda value: value.isoformat() if hasattr(value, "isoformat") else str(value))
        frame["entry_time"] = frame["entry_time"].map(fmt_ts)
        frame["exit_time"] = frame["exit_time"].map(fmt_ts)
        for column in ("entry_level", "entry_price", "sl", "tp", "exit_price"):
            frame[column] = frame[column].map(lambda value: f"{float(value):.6f}")
        frame["r_multiple"] = frame["r_multiple"].map(lambda value: f"{float(value):.6f}")
        frame["equity_after"] = frame["equity_after"].map(lambda value: f"{float(value):.2f}")
        frame["bars_held"] = frame["bars_held"].map(lambda value: str(int(value)))
        frame["trade_id"] = frame["trade_id"].map(lambda value: str(int(value)))
    frame.to_csv(path, index=False)


def write_days(path: Path, days: pd.DataFrame) -> None:
    frame = days.copy()
    if len(frame):
        frame["london_day"] = frame["london_day"].map(
            lambda value: value.isoformat() if hasattr(value, "isoformat") else str(value)
        )
        for column in ("or_high", "or_low", "or_size", "atr_at_or_end"):
            frame[column] = frame[column].map(lambda value: "" if value is None or pd.isna(value) else f"{float(value):.6f}")
    frame.to_csv(path, index=False)

