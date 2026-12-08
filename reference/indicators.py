"""Wilder ATR, matching Pine ``ta.atr`` (RMA of true range seeded with an SMA)."""

from __future__ import annotations


def wilder_atr(high: list[float], low: list[float], close: list[float], period: int) -> list[float]:
    n = len(close)
    atr = [float("nan")] * n
    if n == 0 or period <= 0:
        return atr
    tr = [0.0] * n
    tr[0] = high[0] - low[0]
    for i in range(1, n):
        hl = high[i] - low[i]
        hc = abs(high[i] - close[i - 1])
        lc = abs(low[i] - close[i - 1])
        tr[i] = hl if hl >= hc and hl >= lc else (hc if hc >= lc else lc)
    if n < period:
        return atr
    seed = sum(tr[:period]) / period
    atr[period - 1] = seed
    prev = seed
    span = period - 1
    for i in range(period, n):
        prev = (prev * span + tr[i]) / period
        atr[i] = prev
    return atr
