#!/usr/bin/env python3
"""Run the London opening-range reference backtest."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from reference.alerts import write_alerts
from reference.data import DataError, load_csv
from reference.engine import ConfigError, load_config, run_backtest, write_days, write_trades
from reference.metrics import summarize
from reference.report import (
    render_html,
    save_drawdown_chart,
    save_equity_chart,
    save_price_chart,
    write_summary,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="London ORB Python reference backtest")
    parser.add_argument("--config", required=True, help="Path to config.yaml")
    parser.add_argument("--split", default=None, help="Override split_date (YYYY-MM-DD)")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        cfg = load_config(args.config, split_override=args.split)
        frame, info = load_csv(cfg.data_path)
        result = run_backtest(frame, cfg)
        summary = summarize(result.trades, result.days, cfg)
    except ConfigError as exc:
        print(f"Config error: {exc}", file=sys.stderr)
        return 1
    except DataError as exc:
        print(f"Data error: {exc}", file=sys.stderr)
        return 1

    source_path = Path("data/SOURCE.md")
    source_text = source_path.read_text(encoding="utf-8") if source_path.is_file() else "data/SOURCE.md is missing."

    out = Path(cfg.output_dir)
    out.mkdir(parents=True, exist_ok=True)
    trade_path = out / "trades.csv"
    day_path = out / "days.csv"
    alert_path = out / "alerts.jsonl"
    summary_path = out / "summary.json"
    equity_path = out / "equity.png"
    drawdown_path = out / "drawdown.png"
    price_path = out / "price_trades.png"
    report_path = out / "report.html"

    write_trades(trade_path, result.trades)
    write_days(day_path, result.days)
    write_alerts(str(alert_path), result.alerts)
    write_summary(summary_path, cfg, summary, info, source_text)
    save_equity_chart(equity_path, result.trades, cfg)
    save_drawdown_chart(drawdown_path, result.trades, cfg)
    save_price_chart(price_path, frame, result.trades, result.days, cfg)
    render_html(
        report_path,
        cfg,
        summary,
        result.trades,
        info,
        source_text,
        {"equity": equity_path, "drawdown": drawdown_path, "price": price_path},
        result.alerts,
    )

    whole = summary["all"]
    ins = summary["is"]
    oos = summary["oos"]
    print("London ORB reference backtest")
    print(f"Data: {info['path']}")
    print(f"Bars: {info['bars']}  {info['start']} -> {info['end']}")
    print(f"Duplicate timestamps dropped: {info['duplicates_dropped']}")
    print(
        f"Weekday gaps longer than 30 minutes: {info['weekday_gaps_over_30m']} "
        f"(weekend gaps over 30 minutes, not filled and not counted: {info['weekend_gaps_over_30m']})"
    )
    for example in info.get("weekday_gap_examples", [])[:8]:
        print(f"  gap {example}")
    print(f"Split: {cfg.split_date} 00:00:00 UTC (entry time)")
    print(
        f"Trades: {whole['trades']}  IS: {ins['trades']}  OOS: {oos['trades']}  "
        f"London days: {whole['london_days']}"
    )
    print(
        f"Net R: all {whole['net_r']}  IS {ins['net_r']}  OOS {oos['net_r']}"
    )
    print(
        "Day status: "
        + ", ".join(f"{key}={value}" for key, value in whole["day_statuses"].items())
    )
    print(f"Wrote {trade_path}")
    print(f"Wrote {day_path}")
    print(f"Wrote {summary_path}")
    print(f"Wrote {alert_path}")
    print(f"Wrote {equity_path}")
    print(f"Wrote {drawdown_path}")
    print(f"Wrote {price_path}")
    print(f"Wrote {report_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
