# Pine v6 London Opening-Range Breakout Strategy (AUDUSD M5)

## What this is

A Pine v6 London opening-range breakout strategy on AUDUSD M5 with webhook-ready JSON alerts, plus a Python reference backtester that checks the same rules. Coding showcase for the TradingView offer.

## Features

- Pine `strategy()` with `strategy.entry(..., stop=)`, `strategy.exit`, `strategy.cancel`, and `strategy.close_all`: pending stop orders, a stop, a target, and a time exit, written out in the rules below.
- JSON alert messages on the entry fill, the stop or target exit, and the time exit. The messages carry the ticker, side, prices, stop, and target. Nothing in this repo sends a webhook.
- Session logic on the Europe/London clock, so daylight saving comes from the timezone database rather than from fixed UTC offsets.
- A Python reference report with a fixed spread and slippage, one parameter set, and a fixed in-sample / out-of-sample split. No parameter search.
- Offline Pine file and offline Python. No broker, no exchange API, no webhook endpoint, and no orders sent anywhere.
- AUDUSD M5 London opening-range breakout: a strategy script with a trade list, not an indicator and not a live bot.

## How to run

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python tools/export_data.py
python run_reference.py --config config.yaml
```

`tools/export_data.py` does not export anything. `data/AUDUSD_M5.csv` is already in the repo (see `data/SOURCE.md`). The script only checks that the CSV is present. Open `outputs/report.html` in a browser. It embeds its charts and does not need a network connection.

```bash
pytest -q
python tools/check_pine_static.py
```

Optional: `python run_reference.py --config config.yaml --split 2024-06-01` overrides the split date. `python reference/screenshots.py` rebuilds the three portfolio PNGs from a fresh run, `pytest -q`, and the static check.

To load the Pine file: open TradingView, Pine Editor, paste `pine/LondonORBStrategy.pine`, then Add to chart. The script compiles in Pine v6 on TradingView (verified 8 Dec 2026 on OANDA:AUDUSD, 5-minute). Tester settings to use: AUDUSD, 5-minute bars, Bar Magnifier if the account has it. The script header sets commission and slippage to 0. For a run that charges the same costs as the Python reference, set the tester commission to about 0.8 pips of spread and slippage to 0.2 pips.

The quantity is `equity * risk_percent / 100 / OR_size`, in units of the base currency. On a 10,000 account that is often 50,000–150,000 AUD, a notional of roughly 40,000–100,000 at a 0.66 price. Pine's default margin is 100% of position value, so the tester was rejecting every order and showing no trades. The script sets `margin_long` and `margin_short` to 3.33, which is about 30:1 (100 / 3.33), a retail margin used for major FX pairs. That is enough for the ranges in the reference run, including the tightest traded range (1.8 pips, about 5,900 of margin at a 0.66 price). The Python reference does not model margin. Its result stays in R: `equity * (1 + R * risk_percent / 100)`.

Chart and Strategy Tester screenshots from the TradingView check:

![OANDA:AUDUSD 5-minute chart with the London opening range](docs/screenshots/04_tradingview_chart.png)

![Strategy Tester overview](docs/screenshots/05_tradingview_strategy_tester.png)

## Strategy rules

Bar time is the bar open, stored in UTC. Session checks use Europe/London. A London day is the calendar date in that timezone.

The opening range is the six M5 bars whose London open is in `[08:00, 08:30)`: 08:00, 08:05, 08:10, 08:15, 08:20, and 08:25. The range high is the highest high, the range low is the lowest low, and the range size is the difference. The range is known only when the 08:25 bar has closed.

The trade window is bars whose London open is in `[08:30, 12:00)`. At the end of that window, unfilled stop orders are cancelled.

The time exit is the open of the first bar whose London open is at or after 16:30. If that bar is missing and the next bar is already the next London day, the Python reference exits at that next bar's open and records `time_exit`, because 16:30 on the trade's London day has passed.

After the range is complete, the day is valid only when all six bars exist and `0.5 * ATR(14) <= range size <= 3.0 * ATR(14)`. ATR is Wilder ATR on the 08:25 bar, not on a later bar. An invalid day places no orders. The day log says `skipped_range_filter` or `skipped_incomplete_or`.

A valid day places a buy stop at the range high and a sell stop at the range low. They are one-cancels-the-other: the first fill cancels the other. A buy fills at `max(open, range high)` and a sell at `min(open, range low)`, so a gap through the level fills at the open. If one bar crosses both edges before any position is open, the day is skipped as `ambiguous_both_sides`. The reference does not guess which side printed first. If neither order fills by the close of the 11:55 bar, both are cancelled and the day is `no_breakout`.

The stop and target are set from the range, not from the fill. A long stops at the range low and targets `range high + 1.5 * range size`. A short is the mirror. Nothing trails, moves to break-even, or scales out. On the entry bar and every later bar the checks run in this order: time exit at the open, then the stop, then the target. If one bar touches the stop and the target, the stop is counted. A long exit pays the cost again; a short exit pays it the other way. `cost = (0.8 + 0.2) * 0.0001`.

One trade per London day. After the position closes, the other stop is already cancelled and no new order is placed that day. If the file ends while a trade is open, the reference closes it at the last bar's close with reason `end_of_data`.

1R is always the opening-range size: `abs(entry level - stop)`, where the entry level is the range high for a long and the range low for a short. A gap fill does not change that denominator. Result in R is the cost-adjusted price move divided by that range size. Equity starts at 10,000 account units and updates as `equity * (1 + R * 0.5 / 100)` after each closed trade.

## Alerts and webhooks

Every `strategy.entry`, `strategy.exit`, and `strategy.close_all` call passes `alert_message`. The shape, with prices filled to 5 decimals:

```json
{"script":"London ORB Strategy","event":"entry","ticker":"AUDUSD","tf":"5","side":"BUY","price":0.65432,"sl":0.65210,"tp":0.65765,"london_day":"2024-03-12"}
{"script":"London ORB Strategy","event":"exit","ticker":"AUDUSD","tf":"5","side":"BUY","price":0.65765,"reason":"tp","london_day":"2024-03-12"}
```

`event` is `entry` or `exit`. `reason` on an exit is `sl`, `tp`, or `time_exit` (the Python reference also writes `end_of_data` if the file ends in a trade). Create one TradingView alert on the strategy, set it to "Order fills only", and put `{{strategy.order.alert_message}}` in the message box if you want TradingView to forward that JSON to a webhook URL you control. This repo does not send webhooks. The Python reference writes the same messages, one per line, to `outputs/alerts.jsonl`, using the raw fill and the raw exit price before costs.

## Pine ↔ Python mapping

| Rule | Pine (`pine/LondonORBStrategy.pine`) | Python |
| --- | --- | --- |
| London clock and London day | `hour` / `minute` / `dayofmonth` with `"Europe/London"` | `reference/sessions.py` |
| Six-bar opening range, known at the 08:25 close | Range updated only while the bar open is in `[or_start, or_end)` | `reference/engine.py` collects those minutes and arms orders when the set is complete |
| Orders active from 08:30, not before | Stops are submitted on the last range bar, whose close is 08:30, so the next bar can fill them | Fills are tested from the first bar with London time `>= 08:30` |
| ATR filter on the last range bar | `ta.atr` stored on that bar | `reference/indicators.py` Wilder ATR, read at the 08:25 bar |
| OCO buy stop and sell stop | `strategy.entry(..., stop=)` with an OCA group, then `strategy.cancel` of the other id | Pending flags; the other flag is cleared on the fill |
| Gap through the stop level | TradingView's broker emulator | `max(open, range high)` / `min(open, range low)` |
| Both edges on one bar, no position | Not separated on OHLC; the emulator can fill one side | Day skipped, status `ambiguous_both_sides` |
| Stop at the opposite edge, target at 1.5R from the range edge | `strategy.exit` `stop` and `limit` | Levels stored at the fill; 1R stays the range size |
| Same bar touches stop and target | Emulator chooses; Python counts the stop | Stop is tested before the target |
| Cancel unfilled orders at 12:00 | `strategy.cancel` and `strategy.cancel_all` on the 11:55 bar | No fill is allowed once London time is `>= 12:00` |
| Time exit at the 16:30 open | `strategy.close_all` is sent on the prior bar so it fills at the next open | Exit at the open of the first bar at or after 16:30 |
| One trade per London day | `placed`, `sawTrade`, and `done` reset on the new London day | After a fill the day phase is done |
| Costs, R, and equity | Commission and slippage are 0 in the header; `margin_long` and `margin_short` are 3.33 so the quantity can open. The R result is not recomputed in Pine | `reference/engine.py` cost-adjusted R and equity. No margin model |
| JSON alert text | `alert_message` on entry, on each exit leg (`alert_loss` / `alert_profit`), and on `strategy.close_all` | `reference/alerts.py` |

## Assumptions and limitations

The script compiles in Pine v6 on TradingView (verified 8 Dec 2026). TradingView Strategy Tester results differ from the Python reference because of the data feed, the broker-emulator fills, and the tester date range. Neither set of results is a profit claim.

M5 OHLC cannot tell which side came first when both opening-range edges are crossed in one bar. The Python reference skips that day. Pine's broker emulator can still fill one of the stop orders.

A bar that touches the stop and the target counts as a stop in the Python reference. Fixed spread and slippage are charged on entry and on exit. Sizing in the reference is in R against current equity, not in broker lots. There is no swap. There is no optimisation and no second parameter set after the out-of-sample window.

Pine submits the stop orders on the close of the last opening-range bar (08:25), so they are active from 08:30. Unfilled orders are cancelled only while the strategy is flat, from the 11:55 bar onward. The OCA group and `strategy.cancel` drop the other side after one fill. A same-bar path can still differ from the reference. The two runs are meant to agree on the day, the side, the entry level, the stop, the target, and the exit reason when the fill model allows it.

## In-sample vs out-of-sample

Split by entry time at 2024-01-01 00:00 UTC. One parameter set. IS and OOS final equity and max drawdown each start again at 10,000 account units. The All column is the continuous curve.

| Metric | All | IS | OOS |
| --- | ---: | ---: | ---: |
| Net R | -107.37 | -69.57 | -37.80 |
| Trades | 320 | 163 | 157 |
| Win rate | 37.2% | 31.9% | 42.7% |
| Profit factor | 0.57 | 0.49 | 0.67 |
| Max drawdown | 42.35% | 30.48% | 20.07% |
| Final equity | 5809.77 | 7039.88 | 8252.66 |

One parameter set is used on the whole window. In-sample has 163 trades and net R -69.57 (win rate 31.9%, profit factor 0.49, max drawdown 30.48%). Out-of-sample has 157 trades and net R -37.80 (win rate 42.7%, profit factor 0.67, max drawdown 20.07%). Out-of-sample net R is above the in-sample net R, so the later window is not worse on that measure. Both net R figures are negative. Across both samples there are 320 trades, net R -107.37, and a max drawdown of 42.35% on the compounded equity curve. These figures describe this reference run only.

On this file every London day that passed the range filter also broke one side inside the trade window, so `no_breakout` is 0 and `ambiguous_both_sides` is 0. 178 days were `skipped_range_filter` and 100 were `skipped_incomplete_or`.

## Disclaimer

This is a coding showcase of a Pine Script strategy and a Python reference backtest. It does not guarantee profit, maximum drawdown, or success in any funded-account evaluation. The Python reference results are not TradingView Strategy Tester results and not live results.

## License / reuse

Source is for Ugo's portfolio and client conversations. It is not a licence to republish the strategy as a market product without his say-so.
