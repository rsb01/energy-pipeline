"""Export the hourly mart to Parquet for the Streamlit dashboard.

    python scripts/export_marts.py

The daily GitHub Actions run calls this and commits dashboard/data/, so the
deployed dashboard always shows the latest data without needing the warehouse.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime

import duckdb

from energy_pipeline.config import PROJECT_ROOT, WAREHOUSE_PATH

OUT_DIR = PROJECT_ROOT / "dashboard" / "data"


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    with duckdb.connect(str(WAREHOUSE_PATH), read_only=True) as con:
        df = con.sql("select * from marts.fct_energy_hourly order by ts_utc").df()
    df.to_parquet(OUT_DIR / "energy_hourly.parquet", index=False)
    meta = {
        "exported_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "first_hour_utc": df.ts_utc.min().isoformat(),
        "last_hour_utc": df.ts_utc.max().isoformat(),
        "rows": len(df),
    }
    (OUT_DIR / "meta.json").write_text(json.dumps(meta, indent=2))
    print(f"Exported {len(df)} rows to {OUT_DIR}")


if __name__ == "__main__":
    main()
