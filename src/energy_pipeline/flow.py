"""Prefect flow: extract -> land -> load -> dbt build.

Run locally:
    python -m energy_pipeline.flow                 # last 3 days (default)
    python -m energy_pipeline.flow --days 30       # backfill 30 days
    python -m energy_pipeline.flow --start 2026-01-01 --end 2026-02-01
"""

from __future__ import annotations

import argparse
import subprocess
from datetime import UTC, datetime, timedelta

from prefect import flow, get_run_logger, task

from . import load, smard, weather
from .config import PROJECT_ROOT
from .http import make_session


@task(retries=2, retry_delay_seconds=60)
def extract_smard(start: datetime, end: datetime):
    return smard.extract(make_session(), start, end)


@task(retries=2, retry_delay_seconds=60)
def extract_weather(start: datetime, end: datetime):
    return weather.extract(make_session(), start, end)


@task
def land_and_load(df, source: str) -> int:
    load.write_snapshot(df, source)
    return load.upsert(df, source)


@task
def dbt_build() -> None:
    logger = get_run_logger()
    result = subprocess.run(
        ["dbt", "build", "--project-dir", "transform", "--profiles-dir", "transform"],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
    )
    logger.info(result.stdout[-4000:])
    if result.returncode != 0:
        logger.error(result.stderr[-4000:])
        raise RuntimeError("dbt build failed; see logs above")


@flow(name="energy-daily", log_prints=True)
def energy_daily(start: datetime, end: datetime, run_dbt: bool = True) -> dict[str, int]:
    smard_df = extract_smard(start, end)
    weather_df = extract_weather(start, end)
    counts = {
        "smard": land_and_load(smard_df, "smard"),
        "weather": land_and_load(weather_df, "weather"),
    }
    if run_dbt:
        dbt_build()
    return counts


def _window(args: argparse.Namespace) -> tuple[datetime, datetime]:
    if args.start:
        start = datetime.fromisoformat(args.start).replace(tzinfo=UTC)
        end = datetime.fromisoformat(args.end).replace(tzinfo=UTC) if args.end else None
        return start, end or datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
    # Re-pull a trailing window each day: SMARD revises recent values.
    end = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    return end - timedelta(days=args.days), end


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--days", type=int, default=3, help="trailing days to (re)load")
    parser.add_argument("--start", help="ISO date, UTC (overrides --days)")
    parser.add_argument("--end", help="ISO date, UTC, exclusive")
    parser.add_argument("--skip-dbt", action="store_true")
    args = parser.parse_args()
    start, end = _window(args)
    energy_daily(start, end, run_dbt=not args.skip_dbt)


if __name__ == "__main__":
    main()
