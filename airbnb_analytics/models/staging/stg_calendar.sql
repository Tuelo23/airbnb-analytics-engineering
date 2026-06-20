select
    listing_id,
    date,
    available,
    price,
    minimum_nights,
    maximum_nights,
    has_price,
    is_outlier_price
from {{ source('silver', 'calendar') }}
