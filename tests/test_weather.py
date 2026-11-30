from datetime import UTC, datetime, timedelta

from energy_pipeline import weather
from energy_pipeline.config import OPEN_METEO_ARCHIVE_URL, OPEN_METEO_FORECAST_URL, Location


def test_endpoint_switches_between_archive_and_forecast():
    now = datetime.now(UTC)
    assert weather._endpoint_for(now - timedelta(days=30)) == OPEN_METEO_ARCHIVE_URL
    assert weather._endpoint_for(now - timedelta(days=2)) == OPEN_METEO_FORECAST_URL


def test_extract_location_parses_hourly(fake_session):
    start = datetime(2026, 1, 1, tzinfo=UTC)
    end = start + timedelta(hours=2)
    payload = {
        "hourly": {
            "time": ["2026-01-01T00:00", "2026-01-01T01:00", "2026-01-01T02:00"],
            "temperature_2m": [1.0, 2.0, 3.0],
            "wind_speed_100m": [5.0, 6.0, 7.0],
            "shortwave_radiation": [0.0, 0.0, 10.0],
            "cloud_cover": [100, 90, 80],
        }
    }
    session = fake_session({"open-meteo.com": payload})
    df = weather.extract_location(session, Location("leipzig", 51.34, 12.37), start, end)

    assert len(df) == 2
    assert (df["location"] == "leipzig").all()
    _, params = session.calls[0]
    assert params["timezone"] == "UTC"
    assert params["end_date"] == "2026-01-01"
