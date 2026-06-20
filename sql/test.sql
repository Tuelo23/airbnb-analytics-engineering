-- ====================================
-- Test SQL Queries for Airbnb Case Study (Silver Layer)
-- ====================================

-- 1. List all tables in the database
SELECT name
FROM sqlite_master
WHERE type='table';

-- 2. Row counts for each table
SELECT 'fact_listings' AS table_name, COUNT(*) AS row_count FROM fact_listings
UNION ALL
SELECT 'fact_calendar', COUNT(*) FROM fact_calendar
UNION ALL
SELECT 'fact_reviews', COUNT(*) FROM fact_reviews
UNION ALL
SELECT 'dim_neighbourhoods', COUNT(*) FROM dim_neighbourhoods
UNION ALL
SELECT 'fact_weather', COUNT(*) FROM fact_weather;

-- 3. Preview first few rows from each table
SELECT * FROM fact_listings LIMIT 5;
SELECT * FROM fact_calendar LIMIT 5;
SELECT * FROM fact_reviews LIMIT 5;
SELECT * FROM dim_neighbourhoods LIMIT 5;
SELECT * FROM fact_weather LIMIT 5;

SELECT MIN(date), MAX(date), COUNT(*) 
FROM fact_weather;


SELECT COUNT(*) FROM helper_reviews_aggregated;
SELECT COUNT(*) FROM dim_availabilityAndWeather;
SELECT COUNT(*) FROM golden_airbnb;

SELECT * FROM golden_airbnb LIMIT 10;

-------------------------------
-- Test Golden Layer Views
-------------------------------

SELECT *
FROM golden_airbnb
LIMIT 30;

-- 1. Count total rows in Golden Layer
SELECT COUNT(*) AS total_rows
FROM golden_airbnb;

-- 2. Check how many listings are included
SELECT COUNT(DISTINCT listing_id) AS unique_listings
FROM golden_airbnb;

-- 3. Check how many rows have availability info (non-null availability_date)
SELECT COUNT(*) AS rows_with_availability
FROM golden_airbnb
WHERE availability_date IS NOT NULL;

-- 4. Check how many rows have weather info (non-null temp)
SELECT COUNT(*) AS rows_with_weather
FROM golden_airbnb
WHERE temp IS NOT NULL;

-- 5. Check December 2025 availability + weather coverage
SELECT 
    MIN(availability_date) AS min_date,
    MAX(availability_date) AS max_date,
    COUNT(*) AS total_rows
FROM golden_airbnb
WHERE availability_date BETWEEN '2025-12-01' AND '2025-12-31';

-- 6. Top 10 listings with the most reviews
SELECT 
    listing_id,
    total_reviews,
    avg_comment_length,
    first_review_date,
    last_review_date
FROM golden_airbnb
ORDER BY total_reviews DESC
LIMIT 10;

-- 7. Outlier check - how many listings are flagged
SELECT 
    SUM(CASE WHEN is_outlier_bedrooms = 1 THEN 1 ELSE 0 END) AS outlier_bedrooms,
    SUM(CASE WHEN is_outlier_bathrooms = 1 THEN 1 ELSE 0 END) AS outlier_bathrooms,
    SUM(CASE WHEN is_outlier_price = 1 THEN 1 ELSE 0 END) AS outlier_price
FROM golden_airbnb;


-- Count how many listing_ids in calendar are not in listings
SELECT COUNT(DISTINCT c.listing_id) AS calendar_ids,
       COUNT(DISTINCT l.listing_id) AS listing_ids,
       SUM(CASE WHEN l.listing_id IS NULL THEN 1 ELSE 0 END) AS not_in_listings
FROM fact_calendar c
LEFT JOIN fact_listings l
    ON c.listing_id = l.listing_id;



-- Count how many listing_ids in calendar are not in listings
SELECT COUNT(DISTINCT c.listing_id) AS calendar_ids,
       COUNT(DISTINCT l.listing_id) AS listing_ids,
       SUM(CASE WHEN l.listing_id IS NULL THEN 1 ELSE 0 END) AS not_in_listings
FROM fact_calendar c
LEFT JOIN fact_listings l
    ON c.listing_id = l.listing_id;


SELECT *
FROM fact_weather
LIMIT 30;


SELECT *
FROM golden_airbnb
LIMIT 30;


SELECT name, type 
FROM sqlite_master 
WHERE type='view';


SELECT name 
FROM sqlite_master 
WHERE type='table';

SELECT COUNT(*) FROM golden_airbnb;


SELECT name, type 
FROM sqlite_master 
WHERE type='view';
