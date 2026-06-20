-- Reads from SQLite (sql/airbnd.db), not the Silver CSV: DuckDB's strict CSV
-- parser silently drops ~2,800 rows on quoting edge cases in free-text review
-- comments that pandas tolerates. SQLite was loaded by the same pandas
-- pipeline, so it has the full, correct row count.
select
    listing_id,
    review_id,
    date,
    reviewer_id,
    comments,
    comment_length
from sqlite_db.fact_reviews
