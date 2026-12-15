"""Run the AI evaluations and write a report.

    python -m app.ai.evals                       # every suite, scripted model, no network
    python -m app.ai.evals --suite copilot       # one suite (repeatable)
    python -m app.ai.evals --live                # also run no-model cases on real providers

Agent suites create throwaway accounts, jobs and applications through the API, so point
DATABASE_URL at a development or test database. The command refuses to run in production.
Exit code 0 when every selected suite meets its thresholds, 1 otherwise.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

from app.ai.evals.runner import SUITES, run_suites, write_report
from app.core.config import get_settings


async def _main(args: argparse.Namespace) -> int:
    from app.db.session import dispose_engine

    try:
        report = await run_suites(args.suite, live=args.live)
    finally:
        await dispose_engine()
    js, md = write_report(report, Path(args.out))
    for name, s in report["summary"]["suites"].items():
        metrics = ", ".join(f"{k}={v}" for k, v in s.items() if k not in ("passed", "n"))
        print(f"{'PASS' if s['passed'] else 'FAIL'}  {name:<18} {metrics}")
    print(f"\nReport: {md}  ({js.name} alongside)")
    return 0 if report["summary"]["passed"] else 1


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="python -m app.ai.evals", description=__doc__.split("\n\n")[0]
    )
    parser.add_argument("--suite", action="append", choices=SUITES, help="run only this suite")
    parser.add_argument("--live", action="store_true", help="use configured AI providers too")
    parser.add_argument("--out", default="var/reports/ai-evals", help="report directory")
    args = parser.parse_args()
    if get_settings().environment == "production":
        sys.exit("Refusing to run evaluations against production.")
    sys.exit(asyncio.run(_main(args)))


if __name__ == "__main__":
    main()
