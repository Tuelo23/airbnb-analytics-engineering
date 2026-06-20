select
    l.listing_id,
    l.host_id,
    l.neighbourhood,
    l.parent_city,
    l.latitude,
    l.longitude,
    l.property_type,
    l.room_type,
    l.accommodates,
    l.bedrooms,
    l.bathrooms,
    l.price,
    l.reviews_per_month,
    l.review_scores_rating,
    l.is_outlier_bedrooms,
    l.is_outlier_bathrooms,
    l.is_outlier_price,

    -- Availability + Weather
    aw.date as availability_date,
    aw.available,
    aw.minimum_nights,
    aw.maximum_nights,
    aw.temp,
    aw.humidity,
    aw.condition,
    aw.wind_speed,

    -- Aggregated reviews
    r.total_reviews,
    r.avg_comment_length,
    r.first_review_date,
    r.last_review_date

from {{ ref('fact_listings') }} l
left join {{ ref('int_availability_weather') }} aw
    on l.listing_id = aw.listing_id
left join {{ ref('int_reviews_aggregated') }} r
    on l.listing_id = r.listing_id
