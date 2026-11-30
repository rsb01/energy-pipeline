# ⚡ German Energy Data Pipeline

A scheduled ELT pipeline that collects **hourly German electricity data** (generation by source, grid load, day-ahead prices) from the Bundesnetzagentur's [SMARD](https://www.smard.de) platform and **weather data** from [Open-Meteo](https://open-meteo.com). It loads both into a DuckDB warehouse and models them with dbt into analysis-ready tables, with automated data-quality tests.

It answers questions like:
- What share of Germany's electricity came from renewables yesterday, last month, this year?
- How often do day-ahead prices go negative, and how does that relate to wind and solar output?
- How does weather (wind speed, solar radiation, temperature) drive generation and load?

## Findings (Sep – Nov 2026)

Based on 90 days of hourly data (2,160 hours) loaded by this pipeline.

![Daily price vs renewable share](docs/img/price_vs_renewables.png)

- **Renewables drive the price.** Daily average price and renewable share are strongly
  negatively correlated (r = −0.91 over 88 complete days). Each extra percentage point of
  renewables lowers the daily average by about **€4.1/MWh**. Days under 40 % renewables
  averaged **€279/MWh**; days at 60 % or more averaged **€127/MWh**, less than half.
- **A three-day wind lull was the most expensive stretch.** On 9–11 November wind output
  was 78 % below the rest of the month, renewables fell to 23–26 % of generation, and daily
  average prices reached €317–351/MWh, with a peak hour of €644/MWh.
- **Negative prices are a sunny-season effect.** 36 of the 38 negative-price hours fell in
  September. In November, when solar's share of generation dropped from 23 % to 6 %, there
  were none.

![Average price and solar generation by hour of day](docs/img/hourly_profile.png)

- **Solar shapes the daily price curve.** On average the cheapest hour is 13:00 (€123/MWh),
  at peak solar, and the most expensive is 19:00 (€263/MWh), just after solar output
  drops off while demand is still high.

Charts are generated from the warehouse by `scripts/make_charts.py`.

## Dashboard

An interactive Streamlit dashboard sits on top of the marts: KPIs, daily generation mix,
price vs renewables and the hourly profile, filterable by date range.

**Live demo:** https://energy-pipeline-cf3wttb5hnxai9bhx5xo6b.streamlit.app/

![Dashboard screenshot](docs/img/dashboard.png)

The daily GitHub Actions run exports the latest hourly mart to `dashboard/data/` and
commits it, so the deployed dashboard refreshes itself every day.

Run it locally:

```bash
pip install -e ".[viz]"
python scripts/export_marts.py
streamlit run dashboard/app.py
```

## Architecture

```mermaid
flowchart LR
    A[SMARD API<br/>13 series, hourly] --> C
    B[Open-Meteo API<br/>6 German cities] --> C
    C[Python extractors<br/>retries + backoff] --> D[(Parquet snapshots<br/>data/raw/)]
    C --> E[(DuckDB<br/>raw schema)]
    E --> F[dbt staging views]
    F --> G[dbt marts<br/>fct_energy_hourly<br/>agg_energy_daily]
    G --> H[Dashboards / notebooks]
    P[Prefect flow] -. orchestrates .-> C
    P -. runs .-> F
    S[GitHub Actions cron<br/>daily 06:17 UTC] -. triggers .-> P
```

| Layer | Tool | What it does |
|---|---|---|
| Extract | Python, `requests` | Pulls a trailing window from both APIs, with HTTP retry/backoff |
| Land | Parquet | Immutable snapshot per run, so any load can be replayed |
| Load | DuckDB | Idempotent upsert (delete + insert on natural key in one transaction) |
| Transform | dbt-duckdb | Staging views → fact and aggregate tables |
| Quality | dbt tests | Uniqueness, nulls, accepted values, ranges, cross-source sanity checks |
| Orchestrate | Prefect 3 | Task retries, logging, parameterised backfills |
| Schedule / CI | GitHub Actions | Lint + unit tests + dbt build on every push; daily production run |
| Serve | Streamlit | Dashboard on exported Parquet, refreshed by the daily run |
| Package | Docker | One-command run anywhere |

## Data model

**`marts.fct_energy_hourly`**: one row per UTC hour
- generation (MWh) for 11 sources: solar, wind onshore/offshore, biomass, hydro, lignite, hard coal, gas, …
- `renewable_share`, `total_generation_mwh`, `grid_load_mwh`
- `price_eur_mwh` (DE-LU day-ahead), `is_negative_price`
- national-average weather: temperature, 100 m wind speed, solar radiation, cloud cover
- `ts_local` / `date_local` in Europe/Berlin

**`marts.agg_energy_daily`**: daily rollup by local date: renewable share, average/min/max price, negative-price hours, weather.

## Data quality

21 dbt nodes run on every build, including:
- primary-key uniqueness on raw and mart tables (custom `unique_combination` test, no external packages)
- `accepted_values` on series categories; physical range checks (cloud cover 0–100 %, renewable share 0–1)
- **warn-level** plausibility checks: day-ahead price within −500…4000 €/MWh, total generation within 60 % of grid load (a big gap usually means a series failed to load)
- **source freshness**: warns if data is older than 30 h, errors after 72 h

## Known data issues

- **2026-11-21:** SMARD's hourly day-ahead price series has no values for this day
  (24 hours). Detected automatically by the `assert_price_present` dbt test, which
  warns instead of failing so the rest of the pipeline keeps running.

## Design decisions

- **Trailing-window reloads.** Each daily run re-pulls the last 3 days, because SMARD revises recent values. The upsert makes this safe, so rerunning any window never duplicates rows.
- **ELT, not ETL.** Raw data lands untouched. All business logic lives in version-controlled, tested SQL.
- **DuckDB** keeps the project free and runnable on a laptop. Swapping to Postgres/BigQuery only means changing the dbt adapter and the loader.
- **UTC everywhere, local time derived.** That avoids the DST hour that appears twice or not at all in German local time.
- **CI never calls external APIs.** `scripts/load_sample_data.py` generates synthetic data so the dbt models and tests run deterministically on every push.

## Quickstart

```bash
git clone https://github.com/rsb01/energy-pipeline.git
cd energy-pipeline
python -m venv .venv && source .venv/bin/activate
make install

make sample      # offline demo: synthetic data + dbt build
make run         # real data: last 3 days
make backfill    # real data: last 90 days
make docs        # browse dbt lineage graph + docs
```

Custom window: `python -m energy_pipeline.flow --start 2026-01-01 --end 2026-02-01`

Docker:
```bash
docker build -t energy-pipeline .
docker run --rm -v "$PWD/data:/app/data" energy-pipeline --days 30
```

Query the results:
```python
import duckdb
con = duckdb.connect("data/warehouse.duckdb", read_only=True)
con.sql("select * from marts.agg_energy_daily order by date_local desc limit 7").show()
```

## Project structure

```
├── src/energy_pipeline/   # config, extractors (smard.py, weather.py), loader, Prefect flow
├── transform/             # dbt project: staging + marts models, macros, tests
├── scripts/               # sample data for CI, README charts, dashboard export
├── dashboard/             # Streamlit app + daily-refreshed Parquet data
├── docs/img/              # README charts and dashboard screenshot
├── tests/                 # pytest unit tests (APIs mocked)
├── .github/workflows/     # ci.yml, daily.yml
├── Dockerfile, Makefile, pyproject.toml
```

## Roadmap

- [x] Streamlit dashboard on top of the marts
- [ ] Price forecasting model trained on `fct_energy_hourly`
- [ ] Incremental dbt models once history grows past a few years
- [ ] Alerting (Slack/email) on test failures

## Data sources & licences

- SMARD: Bundesnetzagentur | SMARD.de, licensed CC BY 4.0
- Open-Meteo: weather data under CC BY 4.0
