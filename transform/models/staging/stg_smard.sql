select
    ts_utc,
    series,
    category,
    region,
    value
from {{ source('raw', 'smard') }}
where value is not null
