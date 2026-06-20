-- ==================================
-- Drop old versions if they exist
-- =================================
DROP TABLE IF EXISTS golden_airbnb;
DROP VIEW IF EXISTS dim_availabilityAndWeather;
DROP VIEW IF EXISTS helper_reviews_aggregated;


-- ==================================================
-- Helper View: Aggregated Reviews (2023–2025 window)
-- =================================================
CREATE VIEW helper_reviews_aggregated AS
SELECT 
    listing_id,
    COUNT(*) AS total_reviews,
    AVG(comment_length) AS avg_comment_length,
    MIN(date) AS first_review_date,
    MAX(date) AS last_review_date
FROM fact_reviews
WHERE date >= '2023-01-01'
  AND date <= '2025-07-31'
GROUP BY listing_id;

-- ==================================
-- Helper View: Availability + Weather
-- ==================================
DROP VIEW IF EXISTS dim_availabilityAndWeather;
CREATE VIEW dim_availabilityAndWeather AS
SELECT 
    c.listing_id,
    c.date,
    c.available,
    c.minimum_nights,
    c.maximum_nights,
    w.temp,
    w.humidity,
    w.condition,
    w.wind_speed
FROM fact_calendar c
JOIN fact_weather w
    ON c.date = w.date
WHERE w.date IS NOT NULL;

-- ==================================================
-- Materialized Golden Table: Combined Airbnb Data
-- ==================================================
CREATE TABLE golden_airbnb AS
SELECT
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
    aw.date AS availability_date,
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

FROM fact_listings l
LEFT JOIN dim_availabilityAndWeather aw
    ON l.listing_id = aw.listing_id
LEFT JOIN helper_reviews_aggregated r
    ON l.listing_id = r.listing_id;
