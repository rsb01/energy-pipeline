-- Sanity check across sources: national generation should be within a broad
-- band of grid load (the gap is net imports/exports). A big mismatch usually
-- means a series failed to load. Warn rather than fail.
{{ config(severity='warn') }}

select ts_utc, total_generation_mwh, grid_load_mwh
from {{ ref('fct_energy_hourly') }}
where grid_load_mwh is not null
  and abs(total_generation_mwh - grid_load_mwh) > 0.6 * grid_load_mwh
