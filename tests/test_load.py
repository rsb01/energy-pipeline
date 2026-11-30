import duckdb
import pandas as pd

from energy_pipeline import load


def _frame(value):
    return pd.DataFrame(
        {
            "ts_utc": pd.to_datetime(["2026-01-01T00:00Z", "2026-01-01T01:00Z"], utc=True),
            "series": "solar",
            "category": "generation",
            "region": "DE",
            "filter_id": 4068,
            "value": [value, value],
            "extracted_at": pd.Timestamp.now(tz="UTC"),
        }
    )


def test_upsert_is_idempotent_and_takes_latest_values(tmp_path):
    wh = tmp_path / "wh.duckdb"
    load.upsert(_frame(1.0), "smard", warehouse=wh)
    load.upsert(_frame(2.0), "smard", warehouse=wh)

    with duckdb.connect(str(wh)) as con:
        rows = con.execute("select count(*), sum(value) from raw.smard").fetchone()
    assert rows == (2, 4.0)


def test_write_snapshot_creates_parquet(tmp_path):
    path = load.write_snapshot(_frame(1.0), "smard", raw_dir=tmp_path)
    assert path.exists()
    assert len(pd.read_parquet(path)) == 2
