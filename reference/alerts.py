"""Webhook-ready JSON alert messages. Prices are raw order levels, before costs."""

from __future__ import annotations

from typing import Any


SCRIPT_NAME = "London ORB Strategy"


def _price(value: float) -> float:
    return round(float(value) + 0.0, 5)


def entry_alert(
    ticker: str,
    tf: str,
    side: str,
    price: float,
    sl: float,
    tp: float,
    london_day: str,
) -> dict[str, Any]:
    return {
        "script": SCRIPT_NAME,
        "event": "entry",
        "ticker": ticker,
        "tf": tf,
        "side": side,
        "price": _price(price),
        "sl": _price(sl),
        "tp": _price(tp),
        "london_day": london_day,
    }


def exit_alert(
    ticker: str,
    tf: str,
    side: str,
    price: float,
    reason: str,
    london_day: str,
) -> dict[str, Any]:
    return {
        "script": SCRIPT_NAME,
        "event": "exit",
        "ticker": ticker,
        "tf": tf,
        "side": side,
        "price": _price(price),
        "reason": reason,
        "london_day": london_day,
    }


def dumps_alert(message: dict[str, Any]) -> str:
    """One JSON object with prices forced to 5 decimal places and no extra spaces."""
    if message["event"] == "entry":
        return (
            '{"script":"%s","event":"entry","ticker":"%s","tf":"%s","side":"%s",'
            '"price":%.5f,"sl":%.5f,"tp":%.5f,"london_day":"%s"}'
            % (
                message["script"],
                message["ticker"],
                message["tf"],
                message["side"],
                float(message["price"]),
                float(message["sl"]),
                float(message["tp"]),
                message["london_day"],
            )
        )
    return (
        '{"script":"%s","event":"exit","ticker":"%s","tf":"%s","side":"%s",'
        '"price":%.5f,"reason":"%s","london_day":"%s"}'
        % (
            message["script"],
            message["ticker"],
            message["tf"],
            message["side"],
            float(message["price"]),
            message["reason"],
            message["london_day"],
        )
    )


def write_alerts(path: str, messages: list[dict[str, Any]]) -> None:
    lines = [dumps_alert(message) for message in messages]
    body = ("\n".join(lines) + "\n") if lines else ""
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(body)
