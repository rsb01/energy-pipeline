"""Central configuration: sources, locations and storage paths."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

# Run from the repo root (or set PIPELINE_ROOT). Deriving this from __file__
# breaks under a regular `pip install .`, where the code lives in site-packages.
PROJECT_ROOT = Path(os.getenv("PIPELINE_ROOT", Path.cwd())).resolve()

DATA_DIR = Path(os.getenv("PIPELINE_DATA_DIR", PROJECT_ROOT / "data"))
RAW_DIR = DATA_DIR / "raw"
WAREHOUSE_PATH = Path(os.getenv("PIPELINE_WAREHOUSE", DATA_DIR / "warehouse.duckdb"))

HTTP_TIMEOUT_S = 30

# --- SMARD (Bundesnetzagentur) -------------------------------------------------
# Filter IDs from the SMARD chart_data API. Generation and load are in MWh per
# interval, prices in EUR/MWh.
SMARD_BASE_URL = "https://www.smard.de/app/chart_data"
SMARD_RESOLUTION = "hour"


@dataclass(frozen=True)
class SmardSeries:
    filter_id: int
    region: str
    name: str
    category: str  # generation | load | price


SMARD_SERIES: tuple[SmardSeries, ...] = (
    SmardSeries(4068, "DE", "solar", "generation"),
    SmardSeries(4067, "DE", "wind_onshore", "generation"),
    SmardSeries(1225, "DE", "wind_offshore", "generation"),
    SmardSeries(4066, "DE", "biomass", "generation"),
    SmardSeries(1226, "DE", "hydro", "generation"),
    SmardSeries(1228, "DE", "other_renewables", "generation"),
    SmardSeries(1223, "DE", "lignite", "generation"),
    SmardSeries(4069, "DE", "hard_coal", "generation"),
    SmardSeries(4071, "DE", "natural_gas", "generation"),
    SmardSeries(4070, "DE", "pumped_storage", "generation"),
    SmardSeries(1227, "DE", "other_conventional", "generation"),
    SmardSeries(410, "DE", "grid_load", "load"),
    SmardSeries(4169, "DE-LU", "day_ahead_price", "price"),
)

# --- Open-Meteo ----------------------------------------------------------------
OPEN_METEO_ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
OPEN_METEO_FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
WEATHER_VARIABLES = ("temperature_2m", "wind_speed_100m", "shortwave_radiation", "cloud_cover")


@dataclass(frozen=True)
class Location:
    name: str
    latitude: float
    longitude: float


# A spread of points so the national average reflects both the windy north
# and the sunnier south.
LOCATIONS: tuple[Location, ...] = (
    Location("hamburg", 53.55, 9.99),
    Location("berlin", 52.52, 13.40),
    Location("leipzig", 51.34, 12.37),
    Location("cologne", 50.94, 6.96),
    Location("frankfurt", 50.11, 8.68),
    Location("munich", 48.14, 11.58),
)
