"""Landing (Parquet) and idempotent loading into DuckDB.

Each run writes an immutable Parquet snapshot to data/raw/ and then upserts
into the warehouse with delete-then-insert on the natural key, so reruns and
overlapping backfills never create duplicates.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from pathlib import Path

import duckdb
import pandas as pd

from .config import RAW_DIR, WAREHOUSE_PATH

log = logging.getLogger(__name__)

TABLES = {
    "smard": {
        "key": ("ts_utc", "series", "region"),
        "ddl": """
            CREATE TABLE IF NOT EXISTS raw.smard (
                ts_utc TIMESTAMPTZ NOT NULL,
                series VARCHAR NOT NULL,
                category VARCHAR NOT NULL,
                region VARCHAR NOT NULL,
                filter_id INTEGER NOT NULL,
                value DOUBLE,
                extracted_at TIMESTAMPTZ NOT NULL
            )""",
    },
    "weather": {
        "key": ("ts_utc", "location"),
        "ddl": """
            CREATE TABLE IF NOT EXISTS raw.weather (
                ts_utc TIMESTAMPTZ NOT NULL,
                location VARCHAR NOT NULL,
                temperature_2m DOUBLE,
                wind_speed_100m DOUBLE,
                shortwave_radiation DOUBLE,
                cloud_cover DOUBLE,
                extracted_at TIMESTAMPTZ NOT NULL
            )""",
    },
}


def write_snapshot(df: pd.DataFrame, source: str, raw_dir: Path = RAW_DIR) -> Path:
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    path = raw_dir / source / f"{source}_{stamp}.parquet"
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(path, index=False)
    log.info("Wrote snapshot %s (%d rows)", path, len(df))
    return path


def upsert(df: pd.DataFrame, table: str, warehouse: Path = WAREHOUSE_PATH) -> int:
    if table not in TABLES:
        raise ValueError(f"unknown table {table!r}")
    if df.empty:
        log.warning("No rows to load into raw.%s", table)
        return 0

    spec = TABLES[table]
    key_match = " AND ".join(f"t.{k} = s.{k}" for k in spec["key"])
    warehouse.parent.mkdir(parents=True, exist_ok=True)

    with duckdb.connect(str(warehouse)) as con:
        con.execute("CREATE SCHEMA IF NOT EXISTS raw")
        con.execute(spec["ddl"])
        con.register("staged", df)
        con.execute("BEGIN TRANSACTION")
        con.execute(f"DELETE FROM raw.{table} t USING staged s WHERE {key_match}")
        con.execute(f"INSERT INTO raw.{table} BY NAME SELECT * FROM staged")
        con.execute("COMMIT")
        total = con.execute(f"SELECT count(*) FROM raw.{table}").fetchone()[0]

    log.info("Upserted %d rows into raw.%s (table now %d rows)", len(df), table, total)
    return len(df)
