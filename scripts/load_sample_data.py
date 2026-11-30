"""Load a small synthetic dataset into the warehouse.

Used by CI (so dbt models and tests run without calling external APIs) and for
a quick offline demo. Values are shaped like the real feeds but are NOT real.
"""

from __future__ import annotations

import argparse
from datetime import UTC, datetime, timedelta

import numpy as np
import pandas as pd

from energy_pipeline import load
from energy_pipeline.config import LOCATIONS, SMARD_SERIES

BASE_MWH = {
    "solar": 0,
    "wind_onshore": 9000,
    "wind_offshore": 2500,
    "biomass": 4200,
    "hydro": 1500,
    "other_renewables": 150,
    "lignite": 7000,
    "hard_coal": 2500,
    "natural_gas": 5000,
    "pumped_storage": 600,
    "other_conventional": 1200,
}


def build(days: int, seed: int = 42) -> tuple[pd.DataFrame, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    end = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    hours = pd.date_range(end - timedelta(days=days), end, freq="h", inclusive="left", tz="UTC")
    hod = hours.hour.to_numpy()
    daylight = np.clip(np.sin((hod - 5) / 14 * np.pi), 0, None)
    wind = np.clip(1 + 0.6 * np.sin(np.arange(len(hours)) / 37) + rng.normal(0, 0.15, len(hours)), 0.1, None)

    rows = []
    for s in SMARD_SERIES:
        if s.name == "solar":
            v = 28000 * daylight * rng.uniform(0.6, 1.0, len(hours))
        elif s.name.startswith("wind"):
            v = BASE_MWH[s.name] * wind
        elif s.name == "grid_load":
            v = 52000 + 9000 * np.sin((hod - 6) / 24 * 2 * np.pi) + rng.normal(0, 1500, len(hours))
        elif s.name == "day_ahead_price":
            v = 95 - 0.004 * (28000 * daylight + 11500 * wind) + rng.normal(0, 12, len(hours))
        else:
            v = BASE_MWH[s.name] * rng.uniform(0.85, 1.15, len(hours))
        rows.append(
            pd.DataFrame(
                {
                    "ts_utc": hours,
                    "series": s.name,
                    "category": s.category,
                    "region": s.region,
                    "filter_id": s.filter_id,
                    "value": np.round(v, 2),
                }
            )
        )
    smard = pd.concat(rows, ignore_index=True)

    wrows = []
    for loc in LOCATIONS:
        wrows.append(
            pd.DataFrame(
                {
                    "ts_utc": hours,
                    "location": loc.name,
                    "temperature_2m": np.round(6 + 5 * daylight + rng.normal(0, 1.5, len(hours)), 1),
                    "wind_speed_100m": np.round(7 * wind, 1),
                    "shortwave_radiation": np.round(450 * daylight * rng.uniform(0.3, 1, len(hours)), 1),
                    "cloud_cover": rng.integers(0, 101, len(hours)).astype(float),
                }
            )
        )
    weather = pd.concat(wrows, ignore_index=True)

    now = datetime.now(UTC)
    smard["extracted_at"] = now
    weather["extracted_at"] = now
    return smard, weather


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--days", type=int, default=14)
    args = parser.parse_args()
    smard, weather = build(args.days)
    load.upsert(smard, "smard")
    load.upsert(weather, "weather")
    print(f"Loaded {len(smard)} SMARD rows and {len(weather)} weather rows of sample data.")


if __name__ == "__main__":
    main()
