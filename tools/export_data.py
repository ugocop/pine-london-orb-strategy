#!/usr/bin/env python3
"""CSV export is already done.

``data/AUDUSD_M5.csv`` is committed on main (see ``data/SOURCE.md``).
The Oanda parquet archive is not on this machine and is not read here.
This script does not download, generate, or rewrite market data.
"""

from __future__ import annotations

import sys
from pathlib import Path


def main() -> int:
    path = Path("data/AUDUSD_M5.csv")
    if not path.is_file():
        print(f"Data file not found: {path}", file=sys.stderr)
        return 1
    size = path.stat().st_size
    print(
        f"CSV already present: {path} ({size} bytes). "
        "Export from the Oanda archive was done before this build. Nothing to do."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
