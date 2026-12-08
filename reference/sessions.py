"""UTC to Europe/London session windows. Daylight saving comes from the timezone database."""

from __future__ import annotations

from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo


def zone(name: str) -> ZoneInfo:
    return ZoneInfo(name)


def as_utc(ts: datetime) -> datetime:
    if ts.tzinfo is None:
        return ts.replace(tzinfo=timezone.utc)
    return ts.astimezone(timezone.utc)


def to_session(ts: datetime, session_tz: str) -> datetime:
    return as_utc(ts).astimezone(zone(session_tz))


def minutes_of_day(ts: datetime, session_tz: str) -> int:
    local = to_session(ts, session_tz)
    return local.hour * 60 + local.minute


def session_date(ts: datetime, session_tz: str) -> date:
    return to_session(ts, session_tz).date()


def parse_hhmm(value: str) -> int:
    text = str(value).strip()
    parts = text.split(":")
    if len(parts) != 2:
        raise ValueError(f"Expected HH:MM, got {value!r}")
    hour = int(parts[0])
    minute = int(parts[1])
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise ValueError(f"Clock time out of range: {value!r}")
    return hour * 60 + minute


def in_half_open(minute: int, start: int, end: int) -> bool:
    return start <= minute < end


def expected_or_minutes(or_start: int, or_end: int, bar_minutes: int = 5) -> list[int]:
    if bar_minutes <= 0:
        raise ValueError("bar_minutes must be positive")
    return list(range(or_start, or_end, bar_minutes))


def is_or_bar(ts: datetime, session_tz: str, or_start: int, or_end: int) -> bool:
    return in_half_open(minutes_of_day(ts, session_tz), or_start, or_end)


def is_trade_window_bar(ts: datetime, session_tz: str, or_end: int, trade_window_end: int) -> bool:
    return in_half_open(minutes_of_day(ts, session_tz), or_end, trade_window_end)


def is_time_exit_bar(ts: datetime, session_tz: str, time_exit: int) -> bool:
    return minutes_of_day(ts, session_tz) >= time_exit
