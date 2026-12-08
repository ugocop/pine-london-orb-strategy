# Data source

- Symbol: AUDUSD, timeframe M5, mid OHLC (bid/ask midpoint) with tick volume.
- Feed: Oanda practice API (v20), exported from Ugo's local bar archive.
- Export date: 2026-12-08.
- Timezone: UTC, `time` is the bar open time.
- Window: 2023-01-01 to 2024-11-29 (last bar 2024-11-29 21:55 UTC), 143,345 bars.
- Prices are mid prices, so spread and slippage are charged separately in the backtest.
