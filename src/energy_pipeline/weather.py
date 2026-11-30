"""Extractor for Open-Meteo hourly weather (no API key needed).

The archive API lags real time by a few days, so recent dates come from the
forecast API's past_days window instead.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

import pandas as pd
import requests

from .config import (
    HTTP_TIMEOUT_S,
    LOCATIONS,
    OPEN_METEO_ARCHIVE_URL,
    OPEN_METEO_FORECAST_URL,
    WEATHER_VARIABLES,
    Location,
)

log = logging.getLogger(__name__)

ARCHIVE_LAG = timedelta(days=6)


def _endpoint_for(start: datetime) -> str:
    return OPEN_METEO_ARCHIVE_URL if start < datetime.now(UTC) - ARCHIVE_LAG else OPEN_METEO_FORECAST_URL


def extract_location(session: requests.Session, loc: Location, start: datetime, end: datetime) -> pd.DataFrame:
    params = {
        "latitude": loc.latitude,
        "longitude": loc.longitude,
        "start_date": start.date().isoformat(),
        "end_date": (end - timedelta(seconds=1)).date().isoformat(),
        "hourly": ",".join(WEATHER_VARIABLES),
        "timezone": "UTC",
        "wind_speed_unit": "ms",
    }
    resp = session.get(_endpoint_for(start), params=params, timeout=HTTP_TIMEOUT_S)
    resp.raise_for_status()
    hourly = resp.json()["hourly"]

    df = pd.DataFrame(hourly).rename(columns={"time": "ts_utc"})
    df["ts_utc"] = pd.to_datetime(df["ts_utc"], utc=True)
    df = df[(df["ts_utc"] >= start) & (df["ts_utc"] < end)]
    df.insert(1, "location", loc.name)
    log.info("Open-Meteo %s: %d rows", loc.name, len(df))
    return df


def extract(session: requests.Session, start: datetime, end: datetime) -> pd.DataFrame:
    frames = [extract_location(session, loc, start, end) for loc in LOCATIONS]
    df = pd.concat(frames, ignore_index=True)
    df["extracted_at"] = datetime.now(UTC)
    return df
