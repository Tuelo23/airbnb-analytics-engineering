select
    neighbourhood_id,
    raw_neighbourhood,
    neighbourhood_clean
from {{ ref('stg_neighbourhoods') }}
