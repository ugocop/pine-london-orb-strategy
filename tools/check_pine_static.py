#!/usr/bin/env python3
"""Static checks for pine/LondonORBStrategy.pine. Does not compile Pine."""

from __future__ import annotations

import re
import sys
from pathlib import Path

PINE_PATH = Path("pine/LondonORBStrategy.pine")
OUT_PATH = Path("docs/pine_static_check.txt")

# Config keys that drive the strategy on a chart. Python-only keys are omitted:
# data_path, spread_pips, slippage_pips, start_equity, split_date, output_dir.
PINE_INPUTS = [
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
    "risk_percent",
]


def _calls(text: str, name: str) -> list[str]:
    found = []
    start = 0
    token = name + "("
    while True:
        at = text.find(token, start)
        if at < 0:
            break
        i = at + len(token)
        depth = 1
        buf = []
        while i < len(text) and depth:
            ch = text[i]
            if ch == '"':
                buf.append(ch)
                i += 1
                while i < len(text) and text[i] != '"':
                    buf.append(text[i])
                    if text[i] == "\\":
                        i += 1
                        if i < len(text):
                            buf.append(text[i])
                    i += 1
                if i < len(text):
                    buf.append(text[i])
                    i += 1
                continue
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    i += 1
                    break
            buf.append(ch)
            i += 1
        found.append("".join(buf))
        start = i
    return found


def _balanced(text: str) -> tuple[bool, str]:
    paren = 0
    bracket = 0
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if ch == "/" and i + 1 < n and text[i + 1] == "/":
            nxt = text.find("\n", i)
            i = n if nxt < 0 else nxt
            continue
        if ch == "/" and i + 1 < n and text[i + 1] == "*":
            nxt = text.find("*/", i + 2)
            i = n if nxt < 0 else nxt + 2
            continue
        if ch == '"':
            i += 1
            while i < n and text[i] != '"':
                i += 2 if text[i] == "\\" else 1
            i += 1
            continue
        if ch == "(":
            paren += 1
        elif ch == ")":
            paren -= 1
        elif ch == "[":
            bracket += 1
        elif ch == "]":
            bracket -= 1
        if paren < 0 or bracket < 0:
            return False, "closing bracket before opening bracket"
        i += 1
    if paren != 0 or bracket != 0:
        return False, f"unbalanced parentheses={paren} brackets={bracket}"
    return True, "balanced () and []"


def check(text: str) -> list[str]:
    errors = []
    first = text.splitlines()[0] if text else ""
    if first != "//@version=6":
        errors.append(f"first line must be //@version=6, found {first!r}")
    if "strategy(" not in text:
        errors.append("strategy( is missing")
    if "indicator(" in text:
        errors.append("indicator( is present")
    ok, message = _balanced(text)
    if not ok:
        errors.append(message)
    if "lookahead_on" in text:
        errors.append("lookahead_on is present")
    if re.search(r"offset\s*=\s*-", text):
        errors.append("negative offset= is present")
    entries = _calls(text, "strategy.entry")
    if not entries:
        errors.append("strategy.entry is missing")
    for index, args in enumerate(entries, start=1):
        if "stop=" not in args:
            errors.append(f"strategy.entry call {index} has no stop=")
        if "alert_message=" not in args:
            errors.append(f"strategy.entry call {index} has no alert_message=")
    exits = _calls(text, "strategy.exit")
    if not exits:
        errors.append("strategy.exit is missing")
    for index, args in enumerate(exits, start=1):
        if "alert_message=" not in args:
            errors.append(f"strategy.exit call {index} has no alert_message=")
    if not re.search(r"strategy\.cancel\s*\(", text):
        errors.append("strategy.cancel( is missing")
    for name in PINE_INPUTS:
        if re.search(rf"\b{re.escape(name)}\b", text) is None:
            errors.append(f"Pine input name missing: {name}")
    if re.search(r"\bmartingale\b", text, flags=re.IGNORECASE):
        errors.append("martingale is present")
    if re.search(r"\bgrid\b", text, flags=re.IGNORECASE):
        errors.append("grid is present")
    # 100% margin rejects the risk-percent quantity on a 10k FX account.
    for name in ("margin_long", "margin_short"):
        match = re.search(rf"{name}\s*=\s*([0-9]+(?:\.[0-9]+)?)", text)
        if match is None:
            errors.append(f"{name} is missing from strategy()")
            continue
        if float(match.group(1)) >= 100:
            errors.append(f"{name}={match.group(1)} leaves the default 100% margin and will reject orders")
    return errors


def main() -> int:
    if not PINE_PATH.is_file():
        print(f"Pine file not found: {PINE_PATH}", file=sys.stderr)
        return 1
    text = PINE_PATH.read_text(encoding="utf-8")
    errors = check(text)
    lines = [f"File: {PINE_PATH}", "Result: PASS" if not errors else "Result: FAIL"]
    if errors:
        lines.extend(f"- {item}" for item in errors)
    else:
        lines.append("Checked version, strategy(), margin below 100, brackets, lookahead, offset, orders, alert_message, inputs, and excluded words.")
    report = "\n".join(lines) + "\n"
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(report, encoding="utf-8")
    sys.stdout.write(report)
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
