select
    date_local,
    count(*)                                         as hours,
    sum(total_generation_mwh)                        as total_generation_mwh,
    sum(renewable_mwh)                               as renewable_mwh,
    sum(renewable_mwh) / nullif(sum(total_generation_mwh), 0) as renewable_share,
    sum(grid_load_mwh)                               as grid_load_mwh,
    avg(price_eur_mwh)                               as avg_price_eur_mwh,
    min(price_eur_mwh)                               as min_price_eur_mwh,
    max(price_eur_mwh)                               as max_price_eur_mwh,
    sum(case when is_negative_price then 1 else 0 end) as negative_price_hours,
    avg(avg_temperature_c)                           as avg_temperature_c,
    avg(avg_wind_speed_100m_ms)                      as avg_wind_speed_100m_ms
from {{ ref('fct_energy_hourly') }}
group by date_local
