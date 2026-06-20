# %%
"""
Deloitte Case Study – Airbnb + Weather Data Pipeline
Author: Tuelo Setshedi
Date: 2025-10-01
Version: 1.0
Description:
    This script processes Airbnb and weather data for analysis.
    It includes data loading, cleaning, merging, and saving the final dataset.
"""

# %%
# Import Libraries
import pandas as pd
import numpy as np
import re
from IPython.display import display
import os
import requests
import datetime as dt


# %%
# Step 1: Ingest Airbnb Data (Bronze Layer)

def ingest_airbnb_data():
    reviews_url = "https://data.insideairbnb.com/south-africa/wc/cape-town/2025-06-25/data/reviews.csv.gz"
    listings_url = "https://data.insideairbnb.com/south-africa/wc/cape-town/2025-06-25/data/listings.csv.gz"
    calendar_url = "https://data.insideairbnb.com/south-africa/wc/cape-town/2025-06-25/data/calendar.csv.gz"
    neighbourhoods_url = "https://data.insideairbnb.com/south-africa/wc/cape-town/2025-06-25/visualisations/neighbourhoods.csv"

    # Read CSVs
    reviews_df = pd.read_csv(reviews_url, compression="gzip")
    listings_df = pd.read_csv(listings_url, compression="gzip")
    calendar_df = pd.read_csv(calendar_url, compression="gzip")
    neighbourhoods_df = pd.read_csv(neighbourhoods_url)

    return reviews_df, listings_df, calendar_df, neighbourhoods_df

#%%
# Step 1b: Ingest Weather Data (Open-Meteo — free, no API key required)
# =======================================================================

def simulate_december_weather():
    np.random.seed(42)  # reproducibility

    # Match fact_calendar's date range
    days = pd.date_range("2025-06-25", "2026-12-31")

    df_sim = pd.DataFrame({
        "date": days.strftime("%Y-%m-%d"),
        "temp": np.random.normal(loc=24, scale=3, size=len(days)),       # avg temp ~24°C
        "feels_like": np.random.normal(loc=25, scale=3, size=len(days)), # feels slightly warmer
        "humidity": np.random.randint(40, 85, size=len(days)),           # % humidity
        "condition": np.random.choice(
            ["clear sky", "few clouds", "broken clouds", "light rain"],
            size=len(days),
            p=[0.5, 0.2, 0.2, 0.1]  # probabilities
        ),
        "wind_speed": np.random.uniform(5, 30, size=len(days))           # wind speed in km/h
    })

    print("✅ Simulated Weather Data (2025-06-25 → 2026-12-31)")
    print(df_sim.head())
    print("Shape:", df_sim.shape)

    return df_sim


def ingest_weather_openmeteo():
    """Fetch live Cape Town weather forecast from Open-Meteo (no API key needed)."""
    LAT, LON = -33.9249, 18.4241  # Cape Town coordinates

    url = "https://api.open-meteo.com/v1/forecast"
    params = {
        "latitude": LAT,
        "longitude": LON,
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum,windspeed_10m_max",
        "timezone": "Africa/Johannesburg",
    }

    response = requests.get(url, params=params, timeout=10)
    response.raise_for_status()
    data = response.json()

    daily = data["daily"]
    weather_raw = pd.json_normalize(daily.copy())

    print("✅ Open-Meteo weather data received")
    print(weather_raw.head())
    print("Shape:", weather_raw.shape)

    return weather_raw


try:
    weather_raw = ingest_weather_openmeteo()
except requests.exceptions.RequestException as e:
    print(f"❌ Open-Meteo request failed: {e}")
    print("⚠️ Using simulated weather data instead.")
    weather_raw = simulate_december_weather()



# %%
# Run ingestion
reviews_df, listings_df, calendar_df, neighbourhoods_df = ingest_airbnb_data()

print("✅ Bronze Data Ingested")
print("Reviews:", reviews_df.shape)
print("Listings:", listings_df.shape)
print("Calendar:", calendar_df.shape)
print("Neighbourhoods:", neighbourhoods_df.shape)

#%%
# ==========================
# Step 2: Inspect Bronze Data
# ==========================

def inspect_bronze_data(reviews_df, listings_df, calendar_df, neighbourhoods_df):
    datasets = {
        "Reviews": reviews_df,
        "Listings": listings_df,
        "Calendar": calendar_df,
        "Neighbourhoods": neighbourhoods_df
    }

    for name, df in datasets.items():
        print(f"\n {name} Sample:")
        print(df.head(3))  # show first 3 rows
        print(f"\n{name} Info:")
        print(df.info())
        print(f"\n{name} Null Summary:")
        print(df.isnull().sum().sort_values(ascending=False).head(10))
        print("-" * 50)

# Call inspection function
inspect_bronze_data(reviews_df, listings_df, calendar_df, neighbourhoods_df)

# %%
# ---------------------------
# STEP 3A Helpers for neighbourhoods
# ---------------------------
def _clean_neighbourhood_series(s: pd.Series) -> pd.Series:
    s = (
        s.fillna("Unknown").astype(str)
         .str.strip()
         .str.replace(r"\s+", " ", regex=True)       # collapse spaces
         .str.replace(r"\s*,\s*", ", ", regex=True)  # tidy commas
         .str.title()                                # title case
    )

    # Normalize common variants (extend as needed)
    replacements = {
        "Kaapstad": "Cape Town",
        "Wes-Kaap": "Western Cape",
        "Wc": "Western Cape",
        "Western Province": "Western Cape",
        "Capetown": "Cape Town",
    }
    for k, v in replacements.items():
        s = s.str.replace(k, v, regex=False)

    # Remove duplicated tokens like ", Western Cape, Western Cape"
    s = s.str.replace(r"(, Western Cape)(, Western Cape)+", r"\1", regex=True)
    s = s.str.replace(r"(, South Africa)(, South Africa)+", r"\1", regex=True)

    # Tiny niceties
    s = s.str.replace(" ,", ",", regex=False).str.strip(" ,")

    return s


def _derive_parent_city(s: pd.Series) -> pd.Series:
    low = s.str.lower()
    return np.select(
        [
            low.str.contains("cape town") | low.str.contains("kaapstad"),
            low.str.contains("somerset west"),
            low.str.contains("gordon"),
        ],
        ["Cape Town", "Somerset West", "Gordons Bay"],
        default="Other",
    )

# -------------------------------------------
# Step 3B: Transform Listings (Silver Layer)
# -------------------------------------------
def transform_listings(listings_df: pd.DataFrame) -> pd.DataFrame:
    df = listings_df.copy()

    # --- Select relevant columns (same as your version) ---
    df = df[[
        "id", "host_id", "neighbourhood", "latitude", "longitude",
        "property_type", "room_type", "accommodates",
        "bedrooms", "bathrooms_text", "price",
        "reviews_per_month", "review_scores_rating"
    ]]

    # --- Handle Bathrooms (as before) ---
    df["bathrooms"] = (
        df["bathrooms_text"]
        .str.extract(r"([\d\.]+)")
        .astype(float)
        .fillna(1)   # assume at least 1 bathroom when missing
    )
    df["bathrooms_capped"] = df["bathrooms"].clip(upper=10)
    df["is_outlier_bathrooms"] = (df["bathrooms"] > 10).astype(int)

    # --- Handle Bedrooms (as before) ---
    df["bedrooms_capped"] = df["bedrooms"].fillna(0).clip(upper=10)
    df["is_outlier_bedrooms"] = (df["bedrooms"] > 10).astype(int)

    # --- Handle Price (as before, with safe cast) ---
    df["price"] = (
        df["price"]
        .replace(r"[\$,]", "", regex=True)
        .replace("", np.nan)
        .astype(float)
    )
    df["price_capped"] = df["price"].clip(upper=50000)
    df["is_outlier_price"] = (df["price"] > 50000).astype(int)

    # --- Handle Reviews per Month & Ratings (as before) ---
    df["reviews_per_month"] = df["reviews_per_month"].fillna(0)
    df["review_scores_rating"] = df["review_scores_rating"].fillna(
        df["review_scores_rating"].median()
    )

    # --- NEW: Clean Neighbourhoods + add Parent City ---
    df["neighbourhood"] = _clean_neighbourhood_series(df["neighbourhood"])
    df["parent_city"] = _derive_parent_city(df["neighbourhood"])

    # --- Final Silver View (keeps your schema; adds parent_city) ---
    silver_df = df[[
        "id", "host_id", "neighbourhood", "parent_city",
        "latitude", "longitude",
        "property_type", "room_type", "accommodates",
        "bedrooms_capped", "bathrooms_capped", "price_capped",
        "reviews_per_month", "review_scores_rating",
        "is_outlier_bedrooms", "is_outlier_bathrooms", "is_outlier_price"
    ]].rename(columns={
        "id": "listing_id",
        "bedrooms_capped": "bedrooms",
        "bathrooms_capped": "bathrooms",
        "price_capped": "price"
    })

    print("✅ Listings transformed (Silver)")
    print("\nNulls after cleaning:\n", silver_df.isnull().sum())
    print("Unique neighbourhoods:", silver_df["neighbourhood"].nunique())
    print("\nTop neighbourhoods:\n",
          silver_df["neighbourhood"].value_counts().head(10))

    return silver_df


silver_listings_df = transform_listings(listings_df)

#%%
# -----------------------------------------
# Step 4: Transform Calendar (Silver Layer)
# =========================================

def transform_calendar(calendar_df):
    df = calendar_df.copy()

    # --- Clean price if available ---
    df["price"] = (
        df["price"]
        .replace('[\$,]', '', regex=True)
        .replace('', np.nan)
        .astype(float)
    )

    # --- Convert available to binary ---
    df["available"] = df["available"].map({"t": 1, "f": 0}).fillna(0).astype(int)

    # --- Add price quality flag ---
    df["has_price"] = df["price"].notna().astype(int)

    # --- Cap price outliers only where price exists ---
    df["price_capped"] = df["price"].clip(upper=50000)
    df["is_outlier_price"] = np.where(df["price"] > 50000, 1, 0)

    # --- Final Silver View ---
    silver_df = df[[
        "listing_id", "date", "available", "price_capped",
        "minimum_nights", "maximum_nights", "has_price", "is_outlier_price"
    ]].rename(columns={"price_capped": "price"})

    # --- Summary ---
    print("✅ Calendar transformed (Silver)")
    print("Nulls after cleaning:\n", silver_df.isna().sum())
    print("Silver Calendar shape:", silver_df.shape)

    return silver_df


# Display sample of transformed calendar
silver_calendar = transform_calendar(calendar_df)
display(silver_calendar.head())
#%%
print("Unique values in available:", silver_calendar["available"].unique())
print("Counts:\n", silver_calendar["available"].value_counts(dropna=False))
print("\n📊 Availability Summary:")
print(silver_calendar["available"].value_counts(normalize=True).map("{:.2%}".format))




# %%
# ---------------------------
# Step 5: Transform Reviews (Silver Layer)
# ==========================

def transform_reviews(reviews_df):
    df = reviews_df.copy()

    # --- Select relevant columns ---
    df = df[["listing_id", "id", "date", "reviewer_id", "comments"]].rename(
        columns={"id": "review_id"}
    )

    # --- Convert date ---
    df["date"] = pd.to_datetime(df["date"], errors="coerce")

    # --- Drop duplicates ---
    df = df.drop_duplicates(subset=["review_id"])

    # --- Handle missing values ---
    df["comments"] = df["comments"].fillna("")

    # --- Add simple feature ---
    df["comment_length"] = df["comments"].apply(len)

    print("✅ Reviews transformed (Silver)")
    print("\nNulls after cleaning:")
    print(df.isnull().sum())
    print("Silver Reviews shape:", df.shape)

    return df

# Display sample of transformed reviews
sample_reviews = transform_reviews(reviews_df)
display(sample_reviews.head())
#%%
silver_reviews = transform_reviews(reviews_df)
print(silver_reviews["comment_length"].describe())

# %%
# Step 6: Transform Neighbourhoods (Silver Layer)
# ==========================

def transform_neighbourhoods(neighbourhoods_df):
    df = neighbourhoods_df.copy()

    # Keep only 'neighbourhood'
    df = df[["neighbourhood"]].rename(columns={"neighbourhood": "raw_neighbourhood"})

    # --- Clean text ---
    df["neighbourhood_clean"] = (
        df["raw_neighbourhood"]
        .astype(str)
        .str.strip()
        .str.replace(r"\s+", " ", regex=True)  # normalize spaces
        .str.title()                           # title case
    )

    # Replace blanks with "Unknown"
    df["neighbourhood_clean"] = df["neighbourhood_clean"].replace("", "Unknown")

    # Add surrogate key
    df["neighbourhood_id"] = range(1, len(df) + 1)

    # Drop duplicates based only on clean name
    df = df.drop_duplicates(subset=["neighbourhood_clean"]).reset_index(drop=True)

    print("✅ Neighbourhoods transformed (Silver)")
    print("Shape:", df.shape)

    # Sample
    print("\nSample:\n", df.head(10))

    # Summary stats
    print("\nUnique neighbourhoods:", df["neighbourhood_clean"].nunique())

    # Top 10 most frequent neighbourhoods (if original df is available with counts)
    if "raw_neighbourhood" in neighbourhoods_df.columns:
        print("\nTop 10 neighbourhoods:")
        top_neighbourhoods = (
            neighbourhoods_df["neighbourhood"]
            .value_counts()
            .head(10)
        )
        print(top_neighbourhoods)

    return df


# Run transformation
silver_neighbourhoods = transform_neighbourhoods(neighbourhoods_df)

# Save Silver output
silver_neighbourhoods.to_csv("silver_neighbourhoods.csv", index=False)

# Show unique values count
print("\nUnique neighbourhoods:", silver_neighbourhoods["neighbourhood_clean"].nunique())

# %%
# Step 7: Transform Weather (Silver Layer)
# ========================================

# #def transform_weather(weather_raw):
# #    df = weather_raw.copy()
# #
# #   # --- Select key attributes ---
# #    df_clean = pd.DataFrame([{
# #        "date": dt.date.today().strftime("%Y-%m-%d"),  # today's date as marker
#         "temp": df.get("main.temp", [None])[0],
#         "feels_like": df.get("main.feels_like", [None])[0],
#         "humidity": df.get("main.humidity", [None])[0],
#         "condition": df.get("weather", [{}])[0][0].get("description") if "weather" in df.columns else None,
#         "wind_speed": df.get("wind.speed", [None])[0]
#     }])

#     # --- Fill missing values (keep it simple for now) ---
#     df_clean = df_clean.fillna({"condition": "unknown"})

#     print("✅ Weather transformed (Silver)")
#     print(df_clean.head())
#     print("Shape:", df_clean.shape)

#     return df_clean


# # Display sample of transformed weather
# silver_weather = transform_weather(weather_raw)

# %%
# Step 7B: Simulate Weather Data (June 2025 – December 2026)
# =========================================================
# NOTE: simulate_december_weather() is now defined earlier (Step 1b),
# since it doubles as the fallback for the live Open-Meteo call.

# Run simulation
silver_weather = simulate_december_weather()



#%%
# =====================================
# 7.C Generate Silver Layers before loading
# =====================================

# Step 3: Listings
silver_listings = transform_listings(listings_df)

# Step 4: Calendar
silver_calendar = transform_calendar(calendar_df)

# Step 5: Reviews
silver_reviews = transform_reviews(reviews_df)

# Step 6: Neighbourhoods
silver_neighbourhoods = transform_neighbourhoods(neighbourhoods_df)

# Step 7B: Simulated Weather (replace Step 7)
silver_weather_december = simulate_december_weather() 

#%%

# %% 
#--------------------------------------------------------------------------------
# Optional: Export Silver DataFrames directly to CSV (for Power BI / Power Query)
#-------------------------------------------------------------------------------
import os

# Make sure the folder exists
output_dir = "../exports/silver_csv"
os.makedirs(output_dir, exist_ok=True)

# Save each silver DataFrame
silver_listings.to_csv(os.path.join(output_dir, "silver_listings.csv"), index=False)
silver_calendar.to_csv(os.path.join(output_dir, "silver_calendar.csv"), index=False)
silver_reviews.to_csv(os.path.join(output_dir, "silver_reviews.csv"), index=False)
silver_neighbourhoods.to_csv(os.path.join(output_dir, "silver_neighbourhoods.csv"), index=False)
silver_weather_december.to_csv(os.path.join(output_dir, "silver_weather_december.csv"), index=False)

print(f"✅ Silver CSVs exported to {output_dir}")




# %%
#--------------------------------------------
# Step 8: Load Silver Layers into SQLite
# ============================================
import os
import sqlite3

def load_to_sqlite(db_path, silver_listings, silver_calendar, silver_reviews, silver_neighbourhoods, silver_weather):
    # Ensure the sql folder exists
    os.makedirs(os.path.dirname(db_path), exist_ok=True)

    # This will create the file if it does not exist
    conn = sqlite3.connect(db_path)

    silver_listings.to_sql("fact_listings", conn, if_exists="replace", index=False)
    silver_calendar.to_sql("fact_calendar", conn, if_exists="replace", index=False)
    silver_reviews.to_sql("fact_reviews", conn, if_exists="replace", index=False)
    silver_neighbourhoods.to_sql("dim_neighbourhoods", conn, if_exists="replace", index=False)
    silver_weather.to_sql("fact_weather", conn, if_exists="replace", index=False) 


    conn.close()
    print(f"✅ Silver data loaded into SQLite at: {db_path}")



# %%
db_path = "../sql/airbnd.db"
load_to_sqlite(
    db_path=db_path,
    silver_listings=silver_listings,
    silver_calendar=silver_calendar,
    silver_reviews=silver_reviews,
    silver_neighbourhoods=silver_neighbourhoods,
     silver_weather=silver_weather_december
)


# %%
# -------------------------------------------
# Step 9: Create Golden Layer (Table or Views)
# ============================================

import sqlite3
import os

def create_golden_layer(db_path, sql_file):
    if not os.path.exists(sql_file):
        raise FileNotFoundError(f"❌ SQL file not found: {sql_file}")
    
    conn = None
    try:
        conn = sqlite3.connect(db_path, timeout=30)  # prevent DB locked
        cursor = conn.cursor()

        with open(sql_file, "r") as f:
            sql_script = f.read()

        cursor.executescript(sql_script)
        conn.commit()
        print(f"✅ Golden layer created using {sql_file}")

        cursor.execute("SELECT name, type FROM sqlite_master WHERE type='table' OR type='view';")
        objects = cursor.fetchall()
        print("📊 Objects in DB:", [o[0] for o in objects])

    except sqlite3.Error as e:
        print("❌ SQLite error:", e)
    finally:
        if conn:
            conn.close()


# Build paths safely relative to project root
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
db_path = os.path.join(BASE_DIR, "sql", "airbnd.db")
sql_file = os.path.join(BASE_DIR, "sql", "golden.sql")

create_golden_layer(db_path, sql_file)

# %%-------------------------------------------
# Step 10: Export Golden Layer (with Progress)
# ============================================

import os
import sqlite3
import pandas as pd
from tqdm import tqdm

def export_golden_with_progress(db_path, output_parquet, output_csv, chunksize=50000):
    try:
        import pyarrow as pa
        import pyarrow.parquet as pq
    except ImportError:
        print("❌ pyarrow not installed. Run: pip install pyarrow")
        return

    # 🔹 1. Ensure export folder exists
    os.makedirs(os.path.dirname(output_parquet), exist_ok=True)
    os.makedirs(os.path.dirname(output_csv), exist_ok=True)

    # 🔹 2. Connect to DB
    conn = sqlite3.connect(db_path)

    # 🔹 3. Count rows
    count_query = "SELECT COUNT(*) FROM golden_airbnb;"
    total_rows = conn.execute(count_query).fetchone()[0]
    print(f"📊 Total rows in golden_airbnb: {total_rows:,}")

    # golden_airbnb's review columns (total_reviews, avg_comment_length,
    # first_review_date, last_review_date) come from a LEFT JOIN, so some
    # 50k-row chunks can be entirely NULL in those columns. pyarrow then
    # infers them as type `null` for that chunk, which conflicts with the
    # `double`/`string` type locked in by the first chunk's schema. Fixing
    # the schema explicitly avoids that per-chunk type drift.
    golden_schema = pa.schema([
        ("listing_id", pa.int64()), ("host_id", pa.int64()),
        ("neighbourhood", pa.string()), ("parent_city", pa.string()),
        ("latitude", pa.float64()), ("longitude", pa.float64()),
        ("property_type", pa.string()), ("room_type", pa.string()),
        ("accommodates", pa.int64()), ("bedrooms", pa.float64()),
        ("bathrooms", pa.float64()), ("price", pa.float64()),
        ("reviews_per_month", pa.float64()), ("review_scores_rating", pa.float64()),
        ("is_outlier_bedrooms", pa.int64()), ("is_outlier_bathrooms", pa.int64()),
        ("is_outlier_price", pa.int64()), ("availability_date", pa.string()),
        ("available", pa.int64()), ("minimum_nights", pa.int64()),
        ("maximum_nights", pa.int64()), ("temp", pa.float64()),
        ("humidity", pa.int64()), ("condition", pa.string()),
        ("wind_speed", pa.float64()), ("total_reviews", pa.float64()),
        ("avg_comment_length", pa.float64()), ("first_review_date", pa.string()),
        ("last_review_date", pa.string()),
    ])

    # 🔹 4. Stream export in chunks
    # pandas' to_parquet() has no real append mode (the old `append=True` kwarg
    # was removed by pyarrow). Write row groups directly with ParquetWriter
    # instead, so we never hold more than one chunk in memory at a time.
    query = "SELECT * FROM golden_airbnb"
    sample_rows = []
    rows_processed = 0
    writer = None

    try:
        for chunk in tqdm(pd.read_sql_query(query, conn, chunksize=chunksize),
                          total=total_rows // chunksize + 1, desc="Exporting"):
            table = pa.Table.from_pandas(chunk, schema=golden_schema, preserve_index=False)
            if writer is None:
                writer = pq.ParquetWriter(output_parquet, table.schema)
            writer.write_table(table)

            # Optional: keep a small sample for the CSV export
            if rows_processed < 100_000:
                sample_rows.append(chunk)

            rows_processed += len(chunk)
    finally:
        if writer is not None:
            writer.close()

    # Save sample CSV
    pd.concat(sample_rows).to_csv(output_csv, index=False)

    conn.close()
    print(f"✅ Export completed → {output_parquet}, {output_csv}")


# Example usage
db_path = "../sql/airbnd.db"
output_parquet = "../exports/golden_airbnb.parquet"
output_csv = "../exports/golden_airbnb_sample.csv"

export_golden_with_progress(db_path, output_parquet, output_csv)
