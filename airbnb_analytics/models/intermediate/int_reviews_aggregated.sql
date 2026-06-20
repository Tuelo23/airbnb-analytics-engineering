select
    listing_id,
    count(*) as total_reviews,
    avg(comment_length) as avg_comment_length,
    min(date) as first_review_date,
    max(date) as last_review_date
from {{ ref('stg_reviews') }}
where date >= '2023-01-01'
  and date <= '2025-07-31'
group by listing_id
