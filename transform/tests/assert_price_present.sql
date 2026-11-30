-- Flags hours that have generation data but no day-ahead price.
{{ config(severity='warn') }}

select ts_utc
from {{ ref('fct_energy_hourly') }}
where price_eur_mwh is null