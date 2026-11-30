{% set renewables = ['solar', 'wind_onshore', 'wind_offshore', 'biomass', 'hydro', 'other_renewables'] %}
{% set conventional = ['lignite', 'hard_coal', 'natural_gas', 'pumped_storage', 'other_conventional'] %}

with energy as (
    select
        ts_utc,
        {% for s in renewables + conventional %}
        max(case when series = '{{ s }}' then value end) as {{ s }}_mwh,
        {% endfor %}
        max(case when series = 'grid_load' then value end)       as grid_load_mwh,
        max(case when series = 'day_ahead_price' then value end) as price_eur_mwh
    from {{ ref('stg_smard') }}
    group by ts_utc
),

weather as (
    select
        ts_utc,
        avg(temperature_c)        as avg_temperature_c,
        avg(wind_speed_100m_ms)   as avg_wind_speed_100m_ms,
        avg(solar_radiation_wm2)  as avg_solar_radiation_wm2,
        avg(cloud_cover_pct)      as avg_cloud_cover_pct,
        count(*)                  as weather_locations
    from {{ ref('stg_weather') }}
    group by ts_utc
),

totals as (
    select
        *,
        {% for s in renewables %}coalesce({{ s }}_mwh, 0){% if not loop.last %} + {% endif %}{% endfor %} as renewable_mwh,
        {% for s in conventional %}coalesce({{ s }}_mwh, 0){% if not loop.last %} + {% endif %}{% endfor %} as conventional_mwh
    from energy
)

select
    t.ts_utc,
    timezone('Europe/Berlin', t.ts_utc)                    as ts_local,
    cast(timezone('Europe/Berlin', t.ts_utc) as date)      as date_local,
    {% for s in renewables + conventional %}
    t.{{ s }}_mwh,
    {% endfor %}
    t.renewable_mwh,
    t.conventional_mwh,
    t.renewable_mwh + t.conventional_mwh                   as total_generation_mwh,
    t.renewable_mwh / nullif(t.renewable_mwh + t.conventional_mwh, 0) as renewable_share,
    t.grid_load_mwh,
    t.price_eur_mwh,
    t.price_eur_mwh < 0                                    as is_negative_price,
    w.avg_temperature_c,
    w.avg_wind_speed_100m_ms,
    w.avg_solar_radiation_wm2,
    w.avg_cloud_cover_pct,
    coalesce(w.weather_locations, 0)                       as weather_locations
from totals t
left join weather w using (ts_utc)
where t.renewable_mwh + t.conventional_mwh > 0
