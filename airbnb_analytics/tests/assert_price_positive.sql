-- Fails if any listing has a non-positive price.
-- dbt tests pass when the query returns zero rows.
-- Note: fact_calendar.price is excluded here — Inside Airbnb's Cape Town
-- calendar export doesn't include per-night pricing (has_price is always 0,
-- price always NULL); see NOTES.md Step 3 for confirmation this is a
-- source-data characteristic, not a pipeline bug.
select listing_id, price
from {{ ref('fact_listings') }}
where price <= 0
