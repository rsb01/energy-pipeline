"""German electricity dashboard (Streamlit).

    streamlit run dashboard/app.py

Reads dashboard/data/energy_hourly.parquet, which the daily pipeline run
refreshes (scripts/export_marts.py).
"""

from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

DATA_DIR = Path(__file__).parent / "data"

# Generation sources folded into 8 groups, in fixed palette-slot order
# (validated categorical palette, light mode).
GROUPS: dict[str, tuple[list[str], str]] = {
    "Wind": (["wind_onshore_mwh", "wind_offshore_mwh"], "#257de0"),
    "Solar": (["solar_mwh"], "#f47230"),
    "Biomass": (["biomass_mwh"], "#00b894"),
    "Hydro & other renewables": (["hydro_mwh", "other_renewables_mwh"], "#f2a600"),
    "Natural gas": (["natural_gas_mwh"], "#ee7fac"),
    "Hard coal": (["hard_coal_mwh"], "#008a17"),
    "Lignite": (["lignite_mwh"], "#6a4ce2"),
    "Other conventional": (["pumped_storage_mwh", "other_conventional_mwh"], "#ec4647"),
}
BLUE = "#257de0"
ORANGE = "#f47230"
TEXT_2 = "#666666"

st.set_page_config(page_title="German Electricity Dashboard", page_icon="⚡", layout="wide")


@st.cache_data(ttl=3600)
def load() -> tuple[pd.DataFrame, dict]:
    df = pd.read_parquet(DATA_DIR / "energy_hourly.parquet")
    df["date_local"] = pd.to_datetime(df["date_local"])
    df["hour"] = pd.to_datetime(df["ts_local"]).dt.hour
    meta_path = DATA_DIR / "meta.json"
    meta = json.loads(meta_path.read_text()) if meta_path.exists() else {}
    return df, meta


def daily(df: pd.DataFrame) -> pd.DataFrame:
    agg = {c: "sum" for cols, _ in GROUPS.values() for c in cols}
    agg |= {"renewable_mwh": "sum", "total_generation_mwh": "sum", "price_eur_mwh": "mean", "ts_utc": "count"}
    d = df.groupby("date_local").agg(agg).rename(columns={"ts_utc": "hours"}).reset_index()
    d["renewable_share"] = d.renewable_mwh / d.total_generation_mwh
    return d


df, meta = load()
if df.empty:
    st.error("No data found in dashboard/data/. Run `python scripts/export_marts.py` first.")
    st.stop()

# --- Header & filters ----------------------------------------------------------
st.title("⚡ German Electricity: Generation, Renewables & Prices")
st.caption(
    "Hourly data from SMARD (Bundesnetzagentur) and Open-Meteo, refreshed daily by an automated "
    "pipeline. " + (f"Data through {pd.Timestamp(meta['last_hour_utc']):%d %b %Y %H:%M} UTC." if meta else "")
)

min_d, max_d = df.date_local.min().date(), df.date_local.max().date()
presets = {"Last 7 days": 7, "Last 30 days": 30, "Last 90 days": 90, "All data": None}
c1, c2 = st.columns([1, 2])
preset = c1.selectbox("Time range", list(presets), index=1)
days = presets[preset]
default_start = max(min_d, max_d - timedelta(days=days - 1)) if days else min_d
picked = c2.date_input("Custom dates", (default_start, max_d), min_value=min_d, max_value=max_d)
start, end = picked if isinstance(picked, tuple) and len(picked) == 2 else (default_start, max_d)

sel = df[(df.date_local.dt.date >= start) & (df.date_local.dt.date <= end)]
if sel.empty:
    st.warning("No data in the selected range.")
    st.stop()
d = daily(sel)

# --- KPIs ---------------------------------------------------------------------
k1, k2, k3, k4 = st.columns(4)
k1.metric("Renewable share", f"{sel.renewable_mwh.sum() / sel.total_generation_mwh.sum():.1%}")
k2.metric("Avg day-ahead price", f"€{sel.price_eur_mwh.mean():,.0f}/MWh")
k3.metric("Peak hourly price", f"€{sel.price_eur_mwh.max():,.0f}/MWh")
k4.metric("Negative-price hours", f"{int(sel.is_negative_price.fillna(False).sum())}")

# --- Generation mix -----------------------------------------------------------
# Complete days only, so a partly published day doesn't look like a collapse.
dc = d[d.hours >= 23]
mix = pd.DataFrame({"date_local": dc.date_local})
for name, (cols, _) in GROUPS.items():
    mix[name] = dc[cols].sum(axis=1) / 1000  # GWh
mix_long = mix.melt("date_local", var_name="Source", value_name="GWh")
order = list(GROUPS)
mix_long["order"] = mix_long.Source.map(order.index)

st.subheader("Daily generation mix")
mix_chart = (
    alt.Chart(mix_long)
    .mark_area(stroke="white", strokeWidth=1)
    .encode(
        x=alt.X("date_local:T", title=None),
        y=alt.Y("GWh:Q", title="Generation (GWh/day)", stack="zero"),
        color=alt.Color(
            "Source:N",
            sort=order,
            scale=alt.Scale(domain=order, range=[c for _, c in GROUPS.values()]),
            legend=alt.Legend(orient="top", title=None, columns=4),
        ),
        order=alt.Order("order:Q"),
        tooltip=[
            alt.Tooltip("date_local:T", title="Date"),
            "Source:N",
            alt.Tooltip("GWh:Q", format=",.1f"),
        ],
    )
    .properties(height=340)
)
st.altair_chart(mix_chart, width="stretch")

# --- Price vs renewables & hourly profile --------------------------------------
left, right = st.columns(2)

with left:
    st.subheader("Price vs renewable share (daily)")
    full = d[(d.hours >= 23) & d.price_eur_mwh.notna()].copy()
    full["Renewable share (%)"] = full.renewable_share * 100
    base = alt.Chart(full).encode(
        x=alt.X("Renewable share (%):Q", scale=alt.Scale(zero=False)),
        y=alt.Y("price_eur_mwh:Q", title="Avg price (€/MWh)"),
    )
    points = base.mark_circle(size=90, color=BLUE, stroke="white", strokeWidth=1.5, opacity=1).encode(
        tooltip=[
            alt.Tooltip("date_local:T", title="Date"),
            alt.Tooltip("Renewable share (%):Q", format=".1f"),
            alt.Tooltip("price_eur_mwh:Q", title="Avg price", format=",.1f"),
        ]
    )
    trend = base.transform_regression("Renewable share (%)", "price_eur_mwh").mark_line(
        color=TEXT_2, strokeDash=[5, 4], strokeWidth=1.5
    )
    st.altair_chart((trend + points).properties(height=320), width="stretch")
    if len(full) > 2:
        st.caption(
            f"Correlation r = {full['Renewable share (%)'].corr(full.price_eur_mwh):.2f} over {len(full)} days."
        )

with right:
    st.subheader("Average day by hour")
    prof = sel.groupby("hour").agg(price=("price_eur_mwh", "mean"), solar=("solar_mwh", "mean")).reset_index()
    prof["solar"] = prof.solar / 1000
    hover = alt.selection_point(fields=["hour"], nearest=True, on="pointerover", empty=False)
    x = alt.X(
        "hour:O", title="Hour of day (Berlin time)", axis=alt.Axis(labelAngle=0, values=list(range(0, 24, 3)))
    )
    price_line = (
        alt.Chart(prof)
        .mark_line(color=BLUE, strokeWidth=2, point=alt.OverlayMarkDef(color=BLUE, size=50))
        .encode(
            x=x,
            y=alt.Y("price:Q", title="Avg price (€/MWh)"),
            tooltip=[
                alt.Tooltip("hour:O", title="Hour"),
                alt.Tooltip("price:Q", title="Avg price", format=",.1f"),
            ],
        )
        .add_params(hover)
        .properties(height=170)
    )
    solar_area = (
        alt.Chart(prof)
        .mark_area(color=ORANGE, opacity=0.3, line={"color": ORANGE, "strokeWidth": 2})
        .encode(
            x=x,
            y=alt.Y("solar:Q", title="Avg solar (GWh)"),
            tooltip=[
                alt.Tooltip("hour:O", title="Hour"),
                alt.Tooltip("solar:Q", title="Avg solar GWh", format=",.1f"),
            ],
        )
        .properties(height=120)
    )
    st.altair_chart(alt.vconcat(price_line, solar_area).resolve_scale(x="shared"), width="stretch")

# --- Table & download ---------------------------------------------------------
with st.expander("Daily data table"):
    table = d[["date_local", "hours", "renewable_share", "price_eur_mwh", "total_generation_mwh"]].copy()
    table.columns = ["Date", "Hours", "Renewable share", "Avg price (€/MWh)", "Generation (MWh)"]
    st.dataframe(
        table.sort_values("Date", ascending=False),
        hide_index=True,
        width="stretch",
        column_config={
            "Date": st.column_config.DateColumn(format="YYYY-MM-DD"),
            "Renewable share": st.column_config.NumberColumn(format="percent"),
            "Avg price (€/MWh)": st.column_config.NumberColumn(format="%.1f"),
            "Generation (MWh)": st.column_config.NumberColumn(format="%,.0f"),
        },
    )
    st.download_button("Download CSV", table.to_csv(index=False), "energy_daily.csv", "text/csv")

st.caption(
    "Source: Bundesnetzagentur | SMARD.de (CC BY 4.0), Open-Meteo (CC BY 4.0). "
    "Code: ELT pipeline with DuckDB, dbt and Prefect."
)
