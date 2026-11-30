"""Render the README charts from the warehouse into docs/img/.

    python scripts/make_charts.py

Re-run after a backfill to refresh the images; the Findings text in the README
quotes the numbers this script prints.
"""

from __future__ import annotations

from pathlib import Path

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from energy_pipeline.config import PROJECT_ROOT, WAREHOUSE_PATH  # noqa: E402

OUT_DIR = PROJECT_ROOT / "docs" / "img"

# Reference palette (light mode): validated categorical slots + text/grid inks.
SURFACE = "#ffffff"
TEXT = "#191919"
TEXT_2 = "#666666"
GRID = "#e6e6e6"
SERIES_1 = "#257de0"  # blue
SERIES_2 = "#f47230"  # orange


def _style(ax) -> None:
    ax.set_facecolor(SURFACE)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(GRID)
    ax.tick_params(colors=TEXT_2, labelsize=9, length=0, pad=6)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def _title(fig, title: str, subtitle: str) -> None:
    fig.text(0.06, 0.965, title, fontsize=13, fontweight="bold", color=TEXT, va="top")
    fig.text(0.06, 0.905, subtitle, fontsize=9.5, color=TEXT_2, va="top")


def price_vs_renewables(con, out: Path) -> dict:
    df = con.sql(
        """
        select date_local, renewable_share * 100 as rs_pct, avg_price_eur_mwh as price
        from marts.agg_energy_daily
        where hours >= 23 and avg_price_eur_mwh is not null
        order by date_local
        """
    ).df()
    r = float(np.corrcoef(df.rs_pct, df.price)[0, 1])
    slope, intercept = np.polyfit(df.rs_pct, df.price, 1)

    fig, ax = plt.subplots(figsize=(9, 5.4), dpi=160, facecolor=SURFACE)
    fig.subplots_adjust(left=0.1, right=0.96, top=0.82, bottom=0.12)
    _style(ax)
    xs = np.linspace(df.rs_pct.min(), df.rs_pct.max(), 50)
    ax.plot(xs, slope * xs + intercept, color=TEXT_2, linewidth=1.5, linestyle=(0, (4, 3)), zorder=2)
    ax.scatter(df.rs_pct, df.price, s=46, color=SERIES_1, edgecolor=SURFACE, linewidth=1.5, zorder=3)

    # Call out the most expensive days (a low-wind spell) with one label.
    top = df.nlargest(3, "price").sort_values("date_local")
    span = f"{top.date_local.iloc[0]:%d}–{top.date_local.iloc[-1]:%d %b}"
    if top.date_local.iloc[0].month != top.date_local.iloc[-1].month:
        span = f"{top.date_local.iloc[0]:%d %b} – {top.date_local.iloc[-1]:%d %b}"
    ax.annotate(
        f"Most expensive days ({span}):\nlow wind, little sun",
        (top.rs_pct.max(), top.price.mean()),
        xytext=(30, -6),
        textcoords="offset points",
        fontsize=8.5,
        color=TEXT_2,
        va="center",
        arrowprops={"arrowstyle": "-", "color": TEXT_2, "linewidth": 0.8},
    )
    ax.text(
        0.02,
        0.06,
        f"Dashed line: linear trend, {slope:.1f} €/MWh per +1 pp renewable share",
        transform=ax.transAxes,
        fontsize=8.5,
        color=TEXT_2,
    )
    ax.set_xlabel("Renewable share of generation (%)", color=TEXT_2, fontsize=9.5)
    ax.set_ylabel("Avg day-ahead price (€/MWh)", color=TEXT_2, fontsize=9.5)
    start, end = df.date_local.min(), df.date_local.max()
    _title(
        fig,
        "More renewables, cheaper power",
        f"Daily average day-ahead price vs renewable share, Germany, {start:%d %b} – {end:%d %b %Y} "
        f"({len(df)} days, r = {r:.2f})",
    )
    fig.savefig(out, facecolor=SURFACE)
    plt.close(fig)
    return {"days": len(df), "r": r, "slope": slope}


def hourly_profile(con, out: Path) -> dict:
    df = con.sql(
        """
        select extract(hour from ts_local) as hour,
               avg(price_eur_mwh) as price,
               avg(solar_mwh) / 1000 as solar_gwh
        from marts.fct_energy_hourly
        group by 1 order by 1
        """
    ).df()

    fig, (ax1, ax2) = plt.subplots(
        2,
        1,
        figsize=(9, 6.2),
        dpi=160,
        facecolor=SURFACE,
        sharex=True,
        gridspec_kw={"height_ratios": [1.4, 1], "hspace": 0.35},
    )
    fig.subplots_adjust(left=0.1, right=0.96, top=0.8, bottom=0.1)
    for ax in (ax1, ax2):
        _style(ax)

    ax1.plot(
        df.hour,
        df.price,
        color=SERIES_1,
        linewidth=2,
        marker="o",
        markersize=5,
        markeredgecolor=SURFACE,
        markeredgewidth=1.2,
    )
    lo, hi = df.loc[df.price.idxmin()], df.loc[df.price.idxmax()]
    for row, dy in ((lo, -16), (hi, 10)):
        ax1.annotate(
            f"{row.price:.0f} €",
            (row.hour, row.price),
            xytext=(0, dy),
            textcoords="offset points",
            ha="center",
            fontsize=8.5,
            color=TEXT,
        )
    ax1.set_title("Avg day-ahead price (€/MWh)", loc="left", fontsize=9.5, color=TEXT_2, pad=6)
    ax1.set_ylim(0, hi.price * 1.18)

    ax2.fill_between(df.hour, df.solar_gwh, color=SERIES_2, alpha=0.25, linewidth=0)
    ax2.plot(df.hour, df.solar_gwh, color=SERIES_2, linewidth=2)
    ax2.set_title("Avg solar generation (GWh)", loc="left", fontsize=9.5, color=TEXT_2, pad=6)
    ax2.set_xticks(range(0, 24, 3))
    ax2.set_xticklabels([f"{h:02d}:00" for h in range(0, 24, 3)])
    ax2.set_xlabel("Hour of day (Berlin time)", color=TEXT_2, fontsize=9.5)
    ax2.set_ylim(0)

    _title(
        fig,
        "Solar pulls the midday price down; the evening peak is the expensive hour",
        "Average by hour of day across the whole period",
    )
    fig.savefig(out, facecolor=SURFACE)
    plt.close(fig)
    return {"min_hour": int(lo.hour), "min_price": lo.price, "max_hour": int(hi.hour), "max_price": hi.price}


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    with duckdb.connect(str(WAREHOUSE_PATH), read_only=True) as con:
        a = price_vs_renewables(con, OUT_DIR / "price_vs_renewables.png")
        b = hourly_profile(con, OUT_DIR / "hourly_profile.png")
    print(f"Wrote charts to {OUT_DIR}")
    print(a)
    print(b)


if __name__ == "__main__":
    main()
