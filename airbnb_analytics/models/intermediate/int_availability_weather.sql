select
    c.listing_id,
    c.date,
    c.available,
    c.minimum_nights,
    c.maximum_nights,
    w.temp,
    w.humidity,
    w.condition,
    w.wind_speed
from {{ ref('stg_calendar') }} c
join {{ ref('stg_weather') }} w
    on c.date = w.date
where w.date is not null
