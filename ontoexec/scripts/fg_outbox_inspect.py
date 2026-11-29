"""Read-only local D/E event diagnostics. Requires existing access to the data directory."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import config
from app.fg_events import inspect_event_outbox


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=config.DATA_DIR)
    parser.add_argument("--state", choices=("EXHAUSTED", "READY", "WAITING", "ALL"), default="EXHAUSTED")
    parser.add_argument("--outcome", choices=("success", "accepted", "denied", "failed", "partial", "canceled"))
    parser.add_argument("--limit", type=int, default=50)
    parser.add_argument("--offset", type=int, default=0)
    args = parser.parse_args()
    if not 1 <= args.limit <= 200 or args.offset < 0:
        parser.error("limit must be 1..200 and offset must be non-negative")
    config.DATA_DIR = args.data_dir
    try:
        report = inspect_event_outbox(
            state=args.state,
            outcome=args.outcome or "",
            limit=args.limit,
            offset=args.offset,
        )
    except (OSError, ValueError):
        print("Event outbox is unavailable; no records were changed.", file=sys.stderr)
        return 1
    print(json.dumps(report, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
