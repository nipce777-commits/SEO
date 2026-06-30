"""StadioGo Growth Operator — command-line entrypoint.

Subcommands:
  foundation   Run Phase 1 (discovery + verified backup + rollback). Must pass
               before any change is allowed.
  cycle        Run one adaptive cycle (measure -> strategize -> gated act -> learn).
  loop         Run cycles on an interval (the "heartbeat"; the brain still
               re-strategises freshly each cycle).
  init-db      Create database tables.

Usage:
  python -m scripts.operator_cli foundation
  python -m scripts.operator_cli cycle
  python -m scripts.operator_cli loop --interval 86400
"""

from __future__ import annotations

import argparse
import json
import logging
import time

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("operator")


def _foundation() -> None:
    from seo_bot.orchestrator import run_safety_foundation

    report = run_safety_foundation()
    print(json.dumps({"verified": report.get("verified"), "backup": report.get("backup")}, indent=2))


def _cycle() -> None:
    from seo_bot.orchestrator import run_full_cycle

    print(json.dumps(run_full_cycle(), indent=2, default=str))


def _loop(interval: int) -> None:
    from seo_bot.orchestrator import run_full_cycle

    logger.info("Starting operator loop (interval=%ss). Ctrl-C to stop.", interval)
    while True:
        try:
            run_full_cycle()
        except Exception:
            logger.exception("cycle failed; continuing")
        time.sleep(interval)


def _init_db() -> None:
    from seo_bot.orchestrator import init_database

    init_database()
    print("tables created")


def main() -> None:
    parser = argparse.ArgumentParser(description="StadioGo Growth Operator")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("foundation")
    sub.add_parser("cycle")
    loop = sub.add_parser("loop")
    loop.add_argument("--interval", type=int, default=86400, help="seconds between cycles")
    sub.add_parser("init-db")

    args = parser.parse_args()
    if args.cmd == "foundation":
        _foundation()
    elif args.cmd == "cycle":
        _cycle()
    elif args.cmd == "loop":
        _loop(args.interval)
    elif args.cmd == "init-db":
        _init_db()


if __name__ == "__main__":
    main()
