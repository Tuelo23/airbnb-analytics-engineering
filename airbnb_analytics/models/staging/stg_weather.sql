select
    date,
    temp,
    feels_like,
    humidity,
    condition,
    wind_speed
from {{ source('silver', 'weather') }}
