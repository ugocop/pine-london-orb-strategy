"""Charts and a self-contained HTML report. No external assets."""

from __future__ import annotations

import base64
import html
import json
from datetime import date
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.patches import Rectangle

from reference.engine import Config, fmt_ts
from reference.metrics import equity_path

DISCLAIMER = (
    "This is a coding showcase of a Pine Script strategy and a Python reference backtest. "
    "It does not guarantee profit, maximum drawdown, or success in any funded-account evaluation. "
    "The Python reference results are not TradingView Strategy Tester results and not live results."
)

CHART_DPI = 120
CHART_WIDTH = 12.0


def _fmt_pct(value) -> str:
    if value is None:
        return "n/a"
    return f"{float(value) * 100:.1f}%"


def _fmt_num(value, digits=2) -> str:
    if value is None:
        return "n/a"
    return f"{float(value):.{digits}f}"


def _fmt_pf(value) -> str:
    if value is None:
        return "n/a"
    return f"{float(value):.2f}"


def commentary(summary: dict) -> list[str]:
    ins = summary["is"]
    oos = summary["oos"]
    whole = summary["all"]
    lines = [
        (
            f"One parameter set is used on the whole window. "
            f"In-sample has {ins['trades']} trades and net R {_fmt_num(ins['net_r'])} "
            f"(win rate {_fmt_pct(ins['win_rate'])}, profit factor {_fmt_pf(ins['profit_factor'])}, "
            f"max drawdown {_fmt_num(ins['max_drawdown_pct'])}%)."
        ),
        (
            f"Out-of-sample has {oos['trades']} trades and net R {_fmt_num(oos['net_r'])} "
            f"(win rate {_fmt_pct(oos['win_rate'])}, profit factor {_fmt_pf(oos['profit_factor'])}, "
            f"max drawdown {_fmt_num(oos['max_drawdown_pct'])}%)."
        ),
    ]
    if ins["trades"] and oos["trades"] and oos["net_r"] < ins["net_r"]:
        relation = "Out-of-sample net R is below the in-sample net R, so the later window is worse on that measure."
    elif ins["trades"] and oos["trades"] and oos["net_r"] > ins["net_r"]:
        relation = "Out-of-sample net R is above the in-sample net R, so the later window is not worse on that measure."
    else:
        relation = "Out-of-sample net R is not higher than the in-sample result."
    sign = ""
    if ins["net_r"] is not None and oos["net_r"] is not None and ins["net_r"] < 0 and oos["net_r"] < 0:
        sign = " Both net R figures are negative."
    lines.append(relation + sign + " IS and OOS drawdown and final equity each start again at 10,000 account units.")
    lines.append(
        f"Across both samples there are {whole['trades']} trades, net R {_fmt_num(whole['net_r'])}, "
        f"and a max drawdown of {_fmt_num(whole['max_drawdown_pct'])}% on the compounded equity curve."
    )
    ambiguous = whole["day_statuses"]["ambiguous_both_sides"]
    skipped = whole["day_statuses"]["skipped_range_filter"] + whole["day_statuses"]["skipped_incomplete_or"]
    lines.append(
        f"{skipped} London days are skipped by the range filter or an incomplete opening range, "
        f"and {ambiguous} days are skipped because both stop orders would have filled on the same bar. "
        "A bar that touches the stop and the target counts the stop. Costs are a fixed spread plus slippage."
    )
    lines.append(
        "The figures describe this reference run only. They are not a forecast and not a TradingView Strategy Tester result."
    )
    return lines


def _style_ax(ax) -> None:
    ax.set_facecolor("#ffffff")
    ax.grid(True, color="#e7e5e4", linewidth=0.6)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.tick_params(labelsize=8, colors="#44403c")


def save_equity_chart(path: Path, trades: pd.DataFrame, cfg: Config) -> None:
    stamps, curve, _drawdown = equity_path(trades, cfg.start_equity, cfg.risk_percent)
    fig, ax = plt.subplots(figsize=(CHART_WIDTH, 4.6), dpi=CHART_DPI)
    fig.patch.set_facecolor("#ffffff")
    _style_ax(ax)
    if stamps:
        ax.plot(stamps, curve, color="#0f766e", linewidth=1.6, label="Equity")
        ax.axvline(pd.Timestamp(cfg.split_ts), color="#44403c", linestyle="--", linewidth=1.0, label="IS | OOS")
        ax.legend(frameon=False, fontsize=9)
    ax.set_title("Equity (account units)", loc="left", fontsize=12, color="#1c1917")
    ax.set_ylabel("Account units")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(path, dpi=CHART_DPI)
    plt.close(fig)


def save_drawdown_chart(path: Path, trades: pd.DataFrame, cfg: Config) -> None:
    stamps, _curve, drawdown = equity_path(trades, cfg.start_equity, cfg.risk_percent)
    fig, ax = plt.subplots(figsize=(CHART_WIDTH, 4.6), dpi=CHART_DPI)
    fig.patch.set_facecolor("#ffffff")
    _style_ax(ax)
    if stamps:
        ax.fill_between(stamps, drawdown, 0, color="#b91c1c", alpha=0.25, linewidth=0)
        ax.plot(stamps, drawdown, color="#b91c1c", linewidth=1.2, label="Drawdown")
        ax.axvline(pd.Timestamp(cfg.split_ts), color="#44403c", linestyle="--", linewidth=1.0, label="IS | OOS")
        ax.legend(frameon=False, fontsize=9)
    ax.set_title("Drawdown %", loc="left", fontsize=12, color="#1c1917")
    ax.set_ylabel("Drawdown %")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(path, dpi=CHART_DPI)
    plt.close(fig)


def _candle_index(ax, opens, highs, lows, closes) -> None:
    width = 0.62
    for x, op, hi, lo, cl in zip(range(len(opens)), opens, highs, lows, closes):
        up = cl >= op
        color = "#0f766e" if up else "#b91c1c"
        ax.plot([x, x], [lo, hi], color=color, linewidth=0.8, solid_capstyle="round", zorder=2)
        body = abs(cl - op)
        if body < 1e-8:
            body = 1e-6
        ax.add_patch(
            Rectangle(
                (x - width / 2, min(op, cl)),
                width,
                body,
                facecolor=color,
                edgecolor=color,
                linewidth=0.3,
                zorder=3,
            )
        )


def save_price_chart(path: Path, bars: pd.DataFrame, trades: pd.DataFrame, days: pd.DataFrame, cfg: Config) -> None:
    local = bars["time"].dt.tz_convert(cfg.session_tz)
    traded_days = []
    if len(trades):
        ordered = []
        for value in trades["london_day"].tolist():
            key = value if isinstance(value, date) else date.fromisoformat(str(value)[:10])
            if key not in ordered:
                ordered.append(key)
        traded_days = [day for day in ordered if day > date(2024, 6, 1)][:3]
    if len(traded_days) < 1:
        raise RuntimeError("No traded London day after 2024-06-01 to draw price_trades.png.")

    minutes_all = local.dt.hour * 60 + local.dt.minute
    # Session hours only, so the opening range is not flattened by the overnight move.
    mask = local.dt.date.isin(traded_days) & (minutes_all >= 7 * 60) & (minutes_all <= 17 * 60 + 30)
    view = bars.loc[mask].reset_index(drop=True)
    view_local = view["time"].dt.tz_convert(cfg.session_tz)
    view_minutes = (view_local.dt.hour * 60 + view_local.dt.minute).to_numpy()
    view_dates = list(view_local.dt.date)
    fig, ax = plt.subplots(figsize=(CHART_WIDTH, 6.2), dpi=CHART_DPI)
    fig.patch.set_facecolor("#ffffff")
    _style_ax(ax)
    _candle_index(ax, view["open"].tolist(), view["high"].tolist(), view["low"].tolist(), view["close"].tolist())

    def nearest_x(stamp) -> int:
        target = pd.Timestamp(stamp)
        deltas = (view["time"] - target).abs()
        return int(deltas.to_numpy().argmin())

    day_rows = {}
    if len(days):
        for _, row in days.iterrows():
            key = row["london_day"]
            key = key if isinstance(key, date) else date.fromisoformat(str(key)[:10])
            day_rows[key] = row

    for london_day in traded_days:
        row = day_rows.get(london_day)
        if row is None or row["or_high"] is None or (isinstance(row["or_high"], float) and pd.isna(row["or_high"])):
            continue
        indexes = [i for i, (day, minute) in enumerate(zip(view_dates, view_minutes)) if day == london_day and cfg.or_end_min <= int(minute) <= cfg.time_exit_min]
        if not indexes:
            continue
        ax.hlines(float(row["or_high"]), indexes[0], indexes[-1], colors="#0f766e", linestyles="-", linewidth=1.3, label="OR high" if london_day == traded_days[0] else None, zorder=1)
        ax.hlines(float(row["or_low"]), indexes[0], indexes[-1], colors="#b45309", linestyles="-", linewidth=1.3, label="OR low" if london_day == traded_days[0] else None, zorder=1)

    shown_entry = shown_exit = shown_sl = shown_tp = False
    for _, trade in trades.iterrows():
        key = trade["london_day"]
        key = key if isinstance(key, date) else date.fromisoformat(str(key)[:10])
        if key not in traded_days:
            continue
        x_entry = nearest_x(trade["entry_time"])
        x_exit = nearest_x(trade["exit_time"])
        cost = cfg.cost()
        if trade["side"] == "long":
            entry_y = float(trade["entry_price"]) - cost
            exit_y = float(trade["exit_price"]) + cost
        else:
            entry_y = float(trade["entry_price"]) + cost
            exit_y = float(trade["exit_price"]) - cost
        color = "#0f766e" if trade["side"] == "long" else "#b45309"
        ax.scatter(
            [x_entry],
            [entry_y],
            marker="^" if trade["side"] == "long" else "v",
            s=70,
            color=color,
            zorder=5,
            label="Entry" if not shown_entry else None,
        )
        shown_entry = True
        ax.scatter(
            [x_exit],
            [exit_y],
            marker="x",
            s=64,
            color="#1c1917",
            zorder=5,
            label="Exit" if not shown_exit else None,
        )
        shown_exit = True
        ax.annotate(
            str(trade["exit_reason"]),
            (x_exit, exit_y),
            textcoords="offset points",
            xytext=(6, 8),
            fontsize=9,
            color="#1c1917",
            fontweight="bold",
        )
        ax.hlines(float(trade["sl"]), x_entry, x_exit, colors="#b91c1c", linestyles="--", linewidth=1.0, label="SL" if not shown_sl else None, zorder=1)
        ax.hlines(float(trade["tp"]), x_entry, x_exit, colors="#0369a1", linestyles="--", linewidth=1.0, label="TP" if not shown_tp else None, zorder=1)
        shown_sl = shown_tp = True

    labels = ", ".join(day.isoformat() for day in traded_days)
    ax.set_title(f"AUDUSD M5 — first traded London days after 2024-06-01 ({labels})", loc="left", fontsize=11, color="#1c1917")
    ax.set_ylabel("Price")
    tick_at = []
    tick_labels = []
    last_day = None
    for i, (day, minute) in enumerate(zip(view_dates, view_minutes)):
        if day != last_day or int(minute) % 60 == 0:
            tick_at.append(i)
            tick_labels.append(f"{day.month:02d}-{day.day:02d} {int(minute)//60:02d}:{int(minute)%60:02d}")
            last_day = day
    # Keep about one label per hour, plus the first bar of each day (already included).
    if len(tick_at) > 18:
        keep = [tick_at[0]]
        labels_keep = [tick_labels[0]]
        for pos, label in zip(tick_at[1:], tick_labels[1:]):
            if pos - keep[-1] >= 12:
                keep.append(pos)
                labels_keep.append(label)
        tick_at, tick_labels = keep, labels_keep
    ax.set_xticks(tick_at)
    ax.set_xticklabels(tick_labels, rotation=30, ha="right")
    ax.legend(frameon=False, fontsize=8, ncol=3, loc="upper left")
    fig.tight_layout()
    fig.savefig(path, dpi=CHART_DPI)
    plt.close(fig)


def _embed(path: Path) -> str:
    payload = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{payload}"


def _metric_rows(summary: dict) -> list[tuple[str, str, str, str]]:
    def grab(block, key, kind):
        value = block[key]
        if kind == "int":
            return str(int(value))
        if kind == "r":
            return _fmt_num(value)
        if kind == "rate":
            return _fmt_pct(value)
        if kind == "pf":
            return _fmt_pf(value)
        if kind == "dd":
            return _fmt_num(value)
        if kind == "eq":
            return _fmt_num(value)
        return str(value)

    specs = [
        ("London days", "london_days", "int"),
        ("Days traded", "days_traded", "int"),
        ("Trades", "trades", "int"),
        ("Wins", "wins", "int"),
        ("Losses", "losses", "int"),
        ("Win rate", "win_rate", "rate"),
        ("Profit factor", "profit_factor", "pf"),
        ("Average R", "average_r", "r"),
        ("Net R", "net_r", "r"),
        ("Max drawdown %", "max_drawdown_pct", "dd"),
        ("Final equity", "final_equity", "eq"),
        ("Exits: sl", ("exit_reasons", "sl"), "nested"),
        ("Exits: tp", ("exit_reasons", "tp"), "nested"),
        ("Exits: time_exit", ("exit_reasons", "time_exit"), "nested"),
        ("Exits: end_of_data", ("exit_reasons", "end_of_data"), "nested"),
        ("Days: traded", ("day_statuses", "traded"), "nested"),
        ("Days: no_breakout", ("day_statuses", "no_breakout"), "nested"),
        ("Days: skipped_range_filter", ("day_statuses", "skipped_range_filter"), "nested"),
        ("Days: skipped_incomplete_or", ("day_statuses", "skipped_incomplete_or"), "nested"),
        ("Days: ambiguous_both_sides", ("day_statuses", "ambiguous_both_sides"), "nested"),
    ]
    rows = []
    for label, key, kind in specs:
        cells = []
        for name in ("all", "is", "oos"):
            block = summary[name]
            if kind == "nested":
                cells.append(str(int(block[key[0]][key[1]])))
            else:
                cells.append(grab(block, key, kind))
        rows.append((label, cells[0], cells[1], cells[2]))
    return rows


def render_html(
    path: Path,
    cfg: Config,
    summary: dict,
    trades: pd.DataFrame,
    info: dict,
    source_text: str,
    chart_paths: dict[str, Path],
    alerts: list[dict],
) -> None:
    notes = commentary(summary)
    settings_rows = [
        ("symbol", cfg.symbol),
        ("timeframe", cfg.timeframe),
        ("data_path", cfg.data_path),
        ("pip_size", cfg.pip_size),
        ("session_tz", cfg.session_tz),
        ("or_start", cfg.or_start),
        ("or_end", cfg.or_end),
        ("trade_window_end", cfg.trade_window_end),
        ("time_exit", cfg.time_exit),
        ("atr_period", cfg.atr_period),
        ("min_range_atr", cfg.min_range_atr),
        ("max_range_atr", cfg.max_range_atr),
        ("rr", cfg.rr),
        ("allow_long", cfg.allow_long),
        ("allow_short", cfg.allow_short),
        ("spread_pips", cfg.spread_pips),
        ("slippage_pips", cfg.slippage_pips),
        ("start_equity", cfg.start_equity),
        ("risk_percent", cfg.risk_percent),
        ("split_date", cfg.split_date),
        ("output_dir", cfg.output_dir),
    ]
    start = fmt_ts(info["start"]) if info.get("start") is not None else ""
    end = fmt_ts(info["end"]) if info.get("end") is not None else ""
    metric_html = "".join(
        f"<tr><th>{html.escape(label)}</th><td>{html.escape(a)}</td><td>{html.escape(b)}</td><td>{html.escape(c)}</td></tr>"
        for label, a, b, c in _metric_rows(summary)
    )
    setting_html = "".join(
        f"<tr><th>{html.escape(str(key))}</th><td>{html.escape(str(value))}</td></tr>"
        for key, value in settings_rows
    )
    last = trades.tail(20) if len(trades) else trades
    trade_rows = []
    for _, row in last.iterrows():
        london = row["london_day"]
        london_s = london.isoformat() if hasattr(london, "isoformat") else str(london)[:10]
        trade_rows.append(
            "<tr>"
            + "".join(
                f"<td>{html.escape(str(cell))}</td>"
                for cell in (
                    int(row["trade_id"]),
                    london_s,
                    row["side"],
                    fmt_ts(row["entry_time"]),
                    f"{float(row['entry_level']):.5f}",
                    f"{float(row['entry_price']):.5f}",
                    f"{float(row['sl']):.5f}",
                    f"{float(row['tp']):.5f}",
                    fmt_ts(row["exit_time"]),
                    f"{float(row['exit_price']):.5f}",
                    row["exit_reason"],
                    int(row["bars_held"]),
                    f"{float(row['r_multiple']):.3f}",
                    f"{float(row['equity_after']):.2f}",
                    row["sample"],
                )
            )
            + "</tr>"
        )
    sample_alerts = alerts[:3]
    from reference.alerts import dumps_alert

    alert_block = "\n".join(dumps_alert(message) for message in sample_alerts)
    comment_html = "".join(f"<p>{html.escape(line)}</p>" for line in notes)
    images = {
        "equity": _embed(chart_paths["equity"]),
        "drawdown": _embed(chart_paths["drawdown"]),
        "price": _embed(chart_paths["price"]),
    }
    document = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Pine v6 London Opening-Range Breakout Strategy (AUDUSD M5) — Python reference backtest</title>
<style>
body {{ font-family: Georgia, "Iowan Old Style", serif; color: #1c1917; background: #fafaf9; margin: 0; }}
main {{ max-width: 980px; margin: 0 auto; padding: 32px 20px 64px; }}
h1 {{ font-size: 1.55rem; line-height: 1.3; margin-bottom: 0.2rem; }}
h2 {{ font-size: 1.15rem; margin-top: 2rem; }}
p, li, td, th {{ font-family: "Segoe UI", Helvetica, Arial, sans-serif; }}
.box {{ background: #fff; border: 1px solid #e7e5e4; padding: 14px 16px; margin: 12px 0 18px; }}
table {{ border-collapse: collapse; width: 100%; font-size: 0.92rem; }}
th, td {{ border-bottom: 1px solid #e7e5e4; text-align: right; padding: 5px 8px; vertical-align: top; }}
th:first-child, td:first-child {{ text-align: left; }}
.metrics th:first-child {{ width: 34%; }}
img {{ width: 100%; height: auto; border: 1px solid #e7e5e4; background: #fff; }}
pre {{ white-space: pre-wrap; word-break: break-word; background: #1c1917; color: #fafaf9; padding: 12px; font-size: 0.82rem; }}
.footer {{ font-size: 0.85rem; color: #57534e; margin-top: 28px; }}
.scroll {{ overflow-x: auto; }}
</style>
</head>
<body>
<main>
<h1>Pine v6 London Opening-Range Breakout Strategy (AUDUSD M5) — Python reference backtest.</h1>
<p>Reference run for {html.escape(cfg.symbol)} {html.escape(cfg.timeframe)}. Account units start at {html.escape(str(cfg.start_equity))}.</p>

<h2>Settings</h2>
<div class="box">
<table>{setting_html}</table>
<p>Data source:</p>
<pre>{html.escape(source_text.strip())}</pre>
<p>Date range (UTC): {html.escape(start)} to {html.escape(end)}. Bars: {int(info["bars"])}. Duplicate timestamps dropped: {int(info["duplicates_dropped"])}. Weekday gaps longer than 30 minutes: {int(info["weekday_gaps_over_30m"])}.</p>
</div>

<h2>Assumptions</h2>
<div class="box">
<ul>
<li>Opening range is 08:00–08:30 Europe/London (six M5 bars). Orders are active from 08:30.</li>
<li>OCO buy stop at the range high and sell stop at the range low.</li>
<li>Stop at the opposite edge. Target is 1.5R from the entry level, using the opening-range size as 1R even when the fill gaps through the level.</li>
<li>One trade per London day. Unfilled orders are cancelled at 12:00 London. Time exit at 16:30 London, at that bar's open.</li>
<li>Same-bar stop and target counts as the stop. A bar that crosses both edges with no position skips the day.</li>
<li>Fixed spread and slippage. No optimisation and no parameter change after the out-of-sample window.</li>
</ul>
</div>

<h2>All / IS / OOS</h2>
<div class="box scroll">
<table class="metrics">
<thead><tr><th>Metric</th><th>All</th><th>IS</th><th>OOS</th></tr></thead>
<tbody>
{metric_html}
</tbody>
</table>
</div>

<h2>Equity</h2>
<img alt="Equity curve with the IS/OOS split" src="{images["equity"]}">
<h2>Drawdown</h2>
<img alt="Drawdown percent with the IS/OOS split" src="{images["drawdown"]}">
<h2>Price and trades</h2>
<img alt="Three traded London days with opening range, entries, stops, targets and exits" src="{images["price"]}">

<h2>Last 20 trades</h2>
<div class="box scroll">
<table>
<thead><tr>
<th>id</th><th>London day</th><th>side</th><th>entry time</th><th>entry level</th><th>entry price</th>
<th>sl</th><th>tp</th><th>exit time</th><th>exit price</th><th>reason</th><th>bars</th><th>R</th><th>equity</th><th>sample</th>
</tr></thead>
<tbody>
{''.join(trade_rows)}
</tbody>
</table>
</div>

<h2>Sample alerts</h2>
<pre>{html.escape(alert_block)}</pre>

<h2>Commentary</h2>
{comment_html}

<p class="footer">{html.escape(DISCLAIMER)}</p>
</main>
</body>
</html>
"""
    path.write_text(document, encoding="utf-8")


def write_summary(path: Path, cfg: Config, summary: dict, info: dict, source_text: str) -> None:
    payload = {
        "symbol": cfg.symbol,
        "timeframe": cfg.timeframe,
        "split_date": cfg.split_date,
        "config": {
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
        },
        "data": {
            "path": info["path"],
            "bars": info["bars"],
            "start": fmt_ts(info["start"]),
            "end": fmt_ts(info["end"]),
            "duplicates_dropped": info["duplicates_dropped"],
            "weekday_gaps_over_30m": info["weekday_gaps_over_30m"],
            "source": source_text.strip(),
        },
        "all": summary["all"],
        "is": summary["is"],
        "oos": summary["oos"],
        "commentary": commentary(summary),
    }
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
