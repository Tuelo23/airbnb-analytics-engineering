-- ==============================
-- DDL Silver Layer Schema (SQLite)
-- ==============================

-- Fact: Listings
CREATE TABLE IF NOT EXISTS fact_listings (
    listing_id INTEGER PRIMARY KEY,
    host_id INTEGER NOT NULL,
    neighbourhood TEXT,       -- keep raw neighbourhood text
    latitude REAL,
    longitude REAL,
    property_type TEXT,
    room_type TEXT,
    accommodates INTEGER,
    bedrooms REAL,
    bathrooms REAL,
    price REAL,
    reviews_per_month REAL,
    review_scores_rating REAL,
    is_outlier_bedrooms INTEGER,
    is_outlier_bathrooms INTEGER,
    is_outlier_price INTEGER
);

-- Fact: Calendar
CREATE TABLE IF NOT EXISTS fact_calendar (
    listing_id INTEGER NOT NULL,
    date TEXT NOT NULL,
    available INTEGER,        -- 1 = available, 0 = not
    price REAL,
    minimum_nights INTEGER,
    maximum_nights INTEGER,
    has_price INTEGER,        -- 1 if price present, 0 otherwise
    is_outlier_price INTEGER,
    PRIMARY KEY (listing_id, date)
);

-- Fact: Reviews
CREATE TABLE IF NOT EXISTS fact_reviews (
    review_id INTEGER PRIMARY KEY,
    listing_id INTEGER NOT NULL,
    date TEXT,
    reviewer_id INTEGER,
    reviewer_name TEXT,
    comments TEXT,
    comment_length INTEGER    -- derived column
);

-- Dim: Neighbourhoods
CREATE TABLE IF NOT EXISTS dim_neighbourhoods (
    neighbourhood_id INTEGER PRIMARY KEY AUTOINCREMENT,
    raw_neighbourhood TEXT,
    neighbourhood_clean TEXT,
    parent_city TEXT
);

-- Fact: Weather (optional, we clean later)
CREATE TABLE IF NOT EXISTS fact_weather (
    weather_id INTEGER PRIMARY KEY AUTOINCREMENT,
    date TEXT,
    temperature REAL,
    humidity REAL,
    weather_desc TEXT

);
