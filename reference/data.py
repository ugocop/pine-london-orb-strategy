"""Load and validate the M5 CSV. Missing bars are counted, not filled."""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd


REQUIRED_COLUMNS = ["time", "open", "high", "low", "close", "tick_volume"]


class DataError(Exception):
    pass


def load_csv(path: str | Path) -> tuple[pd.DataFrame, dict]:
    file_path = Path(path)
    if not file_path.is_file():
        raise DataError(f"Data file not found: {file_path}")

    try:
        frame = pd.read_csv(file_path)
    except Exception as exc:  # noqa: BLE001 — surface a single clear message
        raise DataError(f"Could not read CSV {file_path}: {exc}") from exc

    missing = [name for name in REQUIRED_COLUMNS if name not in frame.columns]
    if missing:
        found = ", ".join(str(column) for column in frame.columns)
        raise DataError(
            f"CSV missing required columns: {', '.join(missing)}. Found: {found}"
        )

    frame = frame.loc[:, REQUIRED_COLUMNS].copy()
    try:
        frame["time"] = pd.to_datetime(frame["time"], utc=True, format="%Y-%m-%d %H:%M:%S")
    except Exception as exc:  # noqa: BLE001
        raise DataError(f"Could not parse time as UTC YYYY-MM-DD HH:MM:SS: {exc}") from exc

    if frame["time"].isna().any():
        raise DataError("CSV has blank time values.")

    for column in ("open", "high", "low", "close"):
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
    if frame[["open", "high", "low", "close"]].isna().any().any():
        raise DataError("CSV has missing or non-numeric OHLC values.")

    duplicate_count = int(frame["time"].duplicated().sum())
    frame = frame.drop_duplicates(subset="time", keep="first")
    frame = frame.sort_values("time", kind="mergesort").reset_index(drop=True)

    bad = frame["high"] < frame["low"]
    if bool(bad.any()):
        first = frame.loc[bad, "time"].iloc[0]
        stamp = pd.Timestamp(first).tz_convert("UTC").strftime("%Y-%m-%d %H:%M:%S")
        raise DataError(f"CSV rejected: high < low (first bar {stamp} UTC).")

    gap_count, gap_examples, weekend_gaps = _weekday_gaps(frame["time"])
    info = {
        "path": str(file_path),
        "bars": int(len(frame)),
        "start": frame["time"].iloc[0] if len(frame) else None,
        "end": frame["time"].iloc[-1] if len(frame) else None,
        "duplicates_dropped": duplicate_count,
        "weekday_gaps_over_30m": gap_count,
        "weekend_gaps_over_30m": weekend_gaps,
        "weekday_gap_examples": gap_examples,
    }
    if info["bars"] == 0:
        raise DataError(f"CSV has no bars: {file_path}")
    return frame, info


def _weekday_gaps(times: pd.Series) -> tuple[int, list[str], int]:
    """Count gaps longer than 30 minutes that fall inside the Mon–Fri week.

    A gap that touches Saturday or Sunday, or that runs from Friday across the
    weekend to Monday, is the weekend close and is not counted. Bars are not filled.
    """
    count = 0
    weekend = 0
    examples: list[str] = []
    values = list(times)
    limit = timedelta(minutes=30)
    for left, right in zip(values, values[1:]):
        delta = right.to_pydatetime() - left.to_pydatetime()
        if delta <= limit:
            continue
        start: datetime = left.to_pydatetime()
        end: datetime = right.to_pydatetime()
        weekend_gap = (
            start.weekday() >= 5
            or end.weekday() >= 5
            or end.weekday() < start.weekday()
            or (end.date() - start.date()).days >= 3
        )
        if weekend_gap:
            weekend += 1
            continue
        count += 1
        if len(examples) < 12:
            examples.append(
                f"{start.strftime('%Y-%m-%d %H:%M:%S')} -> {end.strftime('%Y-%m-%d %H:%M:%S')} UTC"
            )
    return count, examples, weekend
