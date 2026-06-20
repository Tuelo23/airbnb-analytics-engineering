select
    raw_neighbourhood,
    neighbourhood_clean,
    neighbourhood_id
from {{ source('silver', 'neighbourhoods') }}
