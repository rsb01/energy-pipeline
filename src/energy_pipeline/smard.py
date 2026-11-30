"""Extractor for the SMARD chart_data API.

The API serves each series in chunks (one week per file at hourly resolution).
An index endpoint lists the chunk start timestamps; we fetch every chunk that
can overlap the requested window and then filter to the window.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

import pandas as pd
import requests

from .config import HTTP_TIMEOUT_S, SMARD_BASE_URL, SMARD_RESOLUTION, SMARD_SERIES, SmardSeries

log = logging.getLogger(__name__)

# Chunks at hourly resolution cover one week; allow a margin for DST shifts.
CHUNK_SPAN = timedelta(days=8)


def _ms(dt: datetime) -> int:
    return int(dt.timestamp() * 1000)


def fetch_index(session: requests.Session, series: SmardSeries, resolution: str = SMARD_RESOLUTION) -> list[int]:
    url = f"{SMARD_BASE_URL}/{series.filter_id}/{series.region}/index_{resolution}.json"
    resp = session.get(url, timeout=HTTP_TIMEOUT_S)
    resp.raise_for_status()
    return sorted(resp.json()["timestamps"])


def fetch_chunk(
    session: requests.Session, series: SmardSeries, chunk_ts: int, resolution: str = SMARD_RESOLUTION
) -> list[list]:
    f, r = series.filter_id, series.region
    url = f"{SMARD_BASE_URL}/{f}/{r}/{f}_{r}_{resolution}_{chunk_ts}.json"
    resp = session.get(url, timeout=HTTP_TIMEOUT_S)
    resp.raise_for_status()
    return resp.json()["series"]


def chunks_for_window(index: list[int], start: datetime, end: datetime) -> list[int]:
    """Chunk timestamps whose span can overlap [start, end)."""
    lo = _ms(start - CHUNK_SPAN)
    hi = _ms(end)
    return [ts for ts in index if lo <= ts < hi]


def extract_series(session: requests.Session, series: SmardSeries, start: datetime, end: datetime) -> pd.DataFrame:
    index = fetch_index(session, series)
    rows: list[list] = []
    for chunk_ts in chunks_for_window(index, start, end):
        rows.extend(fetch_chunk(session, series, chunk_ts))

    df = pd.DataFrame(rows, columns=["ts_ms", "value"])
    # SMARD pads chunks with nulls for hours not yet published.
    df = df.dropna(subset=["value"])
    df["ts_utc"] = pd.to_datetime(df["ts_ms"], unit="ms", utc=True)
    df = df[(df["ts_utc"] >= start) & (df["ts_utc"] < end)]
    df = df.drop(columns="ts_ms").drop_duplicates(subset="ts_utc")
    df["series"] = series.name
    df["category"] = series.category
    df["region"] = series.region
    df["filter_id"] = series.filter_id
    log.info("SMARD %s: %d rows", series.name, len(df))
    return df[["ts_utc", "series", "category", "region", "filter_id", "value"]]


def extract(session: requests.Session, start: datetime, end: datetime) -> pd.DataFrame:
    if start.tzinfo is None or end.tzinfo is None:
        raise ValueError("start and end must be timezone-aware")
    frames = [extract_series(session, s, start, end) for s in SMARD_SERIES]
    df = pd.concat(frames, ignore_index=True)
    df["extracted_at"] = datetime.now(UTC)
    return df
