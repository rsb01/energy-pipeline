from datetime import UTC, datetime, timedelta

from energy_pipeline import smard
from energy_pipeline.config import SmardSeries

SERIES = SmardSeries(4068, "DE", "solar", "generation")
WEEK_MS = 7 * 24 * 3600 * 1000


def ms(dt):
    return int(dt.timestamp() * 1000)


def test_chunks_for_window_includes_chunk_that_started_before_window():
    start = datetime(2026, 11, 20, tzinfo=UTC)
    end = start + timedelta(days=2)
    index = [ms(start - timedelta(days=d)) for d in (20, 13, 3)] + [ms(end + timedelta(days=1))]
    chosen = smard.chunks_for_window(index, start, end)
    assert chosen == [ms(start - timedelta(days=3))]


def test_extract_series_filters_window_and_drops_nulls(fake_session):
    start = datetime(2026, 11, 20, tzinfo=UTC)
    end = start + timedelta(hours=3)
    chunk = ms(start - timedelta(days=1))
    series = [[ms(start + timedelta(hours=h)), float(h)] for h in range(-2, 5)]
    series[3][1] = None  # start + 1h is unpublished

    session = fake_session(
        {
            "index_hour.json": {"timestamps": [chunk]},
            f"_hour_{chunk}.json": {"series": series},
        }
    )
    df = smard.extract_series(session, SERIES, start, end)

    assert list(df["value"]) == [0.0, 2.0]
    assert df["ts_utc"].min() == start
    assert (df["series"] == "solar").all()


def test_extract_requires_aware_datetimes(fake_session):
    import pytest

    with pytest.raises(ValueError):
        smard.extract(fake_session({}), datetime(2026, 1, 1), datetime(2026, 1, 2))
