"""Portfolio PNGs from the reference outputs and from captured command output."""

from __future__ import annotations

import sys
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import matplotlib

matplotlib.use("Agg")
import matplotlib.image as mpimg
import matplotlib.pyplot as plt
import numpy as np

from reference.report import DISCLAIMER

# Pillow is not a direct requirement. Matplotlib can read PNGs; resizing uses numpy.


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


def render_thumbnail(summary: dict, path: Path) -> None:
    columns = ("All", "IS", "OOS")
    keys = ("all", "is", "oos")
    rows = [
        ("Net R", lambda block: _fmt_num(block["net_r"])),
        ("Trades", lambda block: str(block["trades"])),
        ("Win rate", lambda block: _fmt_pct(block["win_rate"])),
        ("Profit factor", lambda block: _fmt_pf(block["profit_factor"])),
        ("Max drawdown", lambda block: f"{_fmt_num(block['max_drawdown_pct'])}%"),
        ("Final equity", lambda block: _fmt_num(block["final_equity"])),
        ("London days", lambda block: str(block["london_days"])),
    ]
    cell = [[label] + [fn(summary[key]) for key in keys] for label, fn in rows]
    fig = plt.figure(figsize=(16, 12), dpi=100)
    fig.patch.set_facecolor("#fafaf9")
    fig.text(
        0.5,
        0.955,
        "Pine v6 London Opening-Range Breakout",
        ha="center",
        va="center",
        fontsize=26,
        fontweight="bold",
        color="#1c1917",
    )
    fig.text(
        0.5,
        0.905,
        "AUDUSD M5  ·  Python reference  ·  fixed IS/OOS split",
        ha="center",
        va="center",
        fontsize=14,
        color="#44403c",
    )
    # The table fills the card from just under the subtitle to just above the disclaimer.
    ax = fig.add_axes([0.07, 0.12, 0.86, 0.74])
    ax.axis("off")
    table = ax.table(
        cellText=cell,
        colLabels=["Metric", *columns],
        loc="center",
        cellLoc="center",
        bbox=[0, 0, 1, 1],
    )
    table.auto_set_font_size(False)
    table.set_fontsize(18)
    for (row, col), item in table.get_celld().items():
        item.set_edgecolor("#e7e5e4")
        if row == 0:
            item.set_facecolor("#1c1917")
            item.set_text_props(color="#fafaf9", fontweight="bold")
        elif col == 0:
            item.set_facecolor("#f5f5f4")
            item.set_text_props(ha="left", color="#1c1917")
        else:
            item.set_facecolor("#ffffff")
    wrapped = textwrap.fill(DISCLAIMER, width=118)
    fig.text(0.5, 0.045, wrapped, ha="center", va="center", fontsize=9, color="#78716c")
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=100)
    plt.close(fig)


def _resize_width(image: np.ndarray, width: int) -> np.ndarray:
    height, current, channels = image.shape[0], image.shape[1], image.shape[2] if image.ndim == 3 else 1
    if current == width:
        return image
    if image.ndim == 2:
        image = np.repeat(image[:, :, None], 3, axis=2)
        channels = 3
    x_idx = (np.linspace(0, current - 1, width)).astype(int)
    y_idx = (np.linspace(0, height - 1, max(1, round(height * width / current)))).astype(int)
    return image[y_idx][:, x_idx]


def render_stack(price_path: Path, equity_path: Path, path: Path) -> None:
    top = mpimg.imread(price_path)
    bottom = mpimg.imread(equity_path)
    if top.dtype != np.float32 and top.dtype != np.float64:
        top = top.astype(np.float32) / 255.0
        bottom = bottom.astype(np.float32) / 255.0
    width = max(top.shape[1], bottom.shape[1])
    top = _resize_width(top, width)
    bottom = _resize_width(bottom, width)
    if top.shape[2] != bottom.shape[2]:
        if top.shape[2] == 3:
            top = np.dstack([top, np.ones(top.shape[:2], dtype=top.dtype)])
        if bottom.shape[2] == 3:
            bottom = np.dstack([bottom, np.ones(bottom.shape[:2], dtype=bottom.dtype)])
    gap = np.ones((16, width, top.shape[2]), dtype=top.dtype)
    stacked = np.vstack([top, gap, bottom])
    path.parent.mkdir(parents=True, exist_ok=True)
    plt.imsave(path, stacked)


def render_terminal(text: str, path: Path) -> None:
    wrapped_lines = []
    for line in text.splitlines():
        wrapped_lines.extend(textwrap.wrap(line, width=140, replace_whitespace=False) or [""])
    body = "\n".join(wrapped_lines)
    line_count = max(1, body.count("\n") + 1)
    height = max(9.0, line_count * 0.28 + 0.8)
    fig = plt.figure(figsize=(16, height), dpi=100)
    fig.patch.set_facecolor("#0d1117")
    ax = fig.add_axes([0.02, 0.02, 0.96, 0.96])
    ax.set_facecolor("#0d1117")
    ax.axis("off")
    ax.text(
        0.0,
        1.0,
        body,
        family="DejaVu Sans Mono",
        fontsize=11,
        color="#e6edf3",
        va="top",
        ha="left",
        linespacing=1.25,
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=100, facecolor=fig.get_facecolor())
    plt.close(fig)


def main() -> int:
    import json
    import subprocess
    import sys

    root = ROOT
    commands = [
        [sys.executable, "run_reference.py", "--config", "config.yaml"],
        [sys.executable, "-m", "pytest", "-q"],
        [sys.executable, "tools/check_pine_static.py"],
    ]
    chunks = []
    for command in commands:
        done = subprocess.run(command, cwd=root, capture_output=True, text=True)
        shown = "$ python " + " ".join(command[1:]) + "\n" + done.stdout
        if done.stderr:
            shown += done.stderr
        if done.returncode != 0:
            shown += f"\n[exit {done.returncode}]\n"
        chunks.append(shown.rstrip() + "\n")
    capture = "\n".join(chunks)
    log_path = root / "docs" / "terminal_capture.txt"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_path.write_text(capture, encoding="utf-8")

    summary = json.loads((root / "outputs" / "summary.json").read_text(encoding="utf-8"))
    shots = root / "docs" / "screenshots"
    render_thumbnail(summary, shots / "01_thumbnail_metrics.png")
    render_stack(
        root / "outputs" / "price_trades.png",
        root / "outputs" / "equity.png",
        shots / "02_chart_price_trades_equity.png",
    )
    render_terminal(capture, shots / "03_terminal_run_and_pytest.png")
    print(f"Wrote {shots / '01_thumbnail_metrics.png'}")
    print(f"Wrote {shots / '02_chart_price_trades_equity.png'}")
    print(f"Wrote {shots / '03_terminal_run_and_pytest.png'}")
    print(f"Wrote {log_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
