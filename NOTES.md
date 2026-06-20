# Build Log — Airbnb Analytics Engineering Pipeline

Running notes for the dbt / testing / CI-CD / orchestration learning project.
Goal: close the Analytics Engineer II skill gaps (CI/CD, testing frameworks,
orchestration) for the Capitec application, on top of the existing
medallion-architecture pipeline (`src/pipeline.py`).

Format per step: **What we did → Errors hit → How we fixed them → What's next**

---

## Step 1 — Replace OpenWeatherMap with Open-Meteo
**Date:** 2026-06-20
**File:** `src/pipeline.py`

### What we did
- Removed the dead, commented-out OpenWeatherMap block (expired API key).
- Added `ingest_weather_openmeteo()` — calls Open-Meteo's free forecast API
  (no key required) for Cape Town (-33.9249, 18.4241), returning daily
  temperature max/min, precipitation, and windspeed.
- Wrapped the call in `try/except requests.exceptions.RequestException`,
  falling back to the existing `simulate_december_weather()` on failure —
  same safety pattern the original code already used.
- Re-enabled `import requests` (was commented out).

### Errors hit
1. **Ordering bug (pre-existing, not introduced by this change):**
   `simulate_december_weather()` was called on line 81 but not *defined*
   until line 424. Only worked by accident in VS Code's Jupyter-cell mode
   (cells run out of file order); would `NameError` as a plain script.
   **Fix:** moved the function definition up to Step 1b, before its first
   use as a fallback. Removed the now-duplicate definition further down
   (the later call site at the old "Step 7B" still works since the def now
   runs earlier).
2. **`ModuleNotFoundError: No module named 'requests'`** when testing
   against system Python 3 — the project's `venv/` already has it
   (`requests==2.32.5`), system Python doesn't. **Fix:** none needed in
   code; just confirmed to always run this project through `venv/bin/python3`
   (or `source venv/bin/activate` first), not bare `python3`.

### What we verified
- Standalone smoke test of the Open-Meteo call (outside the full pipeline,
  since the full pipeline pulls multi-GB remote CSVs) returned live data:
  `2026-06-20: temp_max=26.8°C`, etc. Confirms the endpoint, params, and
  parsing (`pd.json_normalize(data['daily'])`) are correct.
- `ast.parse()` on the full `pipeline.py` — syntax is valid.
- Did **not** yet run the full end-to-end pipeline (multi-GB downloads,
  long runtime) — full run is a separate verification step before we trust
  the SQLite output for dbt modeling in Step 2.

### Known limitation to flag honestly
Open-Meteo's free **forecast** endpoint only returns ~upcoming days (not
the full 2025-06-25 → 2026-12-31 historical+future range the simulated data
covers). For now the simulated data still backs the long-range `fact_weather`
table; the live API call is a real, working data source but a smaller
window. If we want true historical coverage later, Open-Meteo's **Historical
Weather API** (`archive-api.open-meteo.com`) is the next add-on — flagged
here, not built yet (avoiding scope creep on Step 1).

### Next
- **Step 2:** Port the Silver transforms (`pipeline.py` steps 3–7) into dbt
  models using `dbt-core` + `dbt-duckdb`, reading the existing Silver CSVs
  in `exports/silver_csv/`.
- Before Step 2: confirm `dbt-core` and `dbt-duckdb` aren't installed yet
  (check `venv/bin/pip list`), then install together.

---

## Sanity check — full pipeline run
**Date:** 2026-06-20
**Command:** `venv/bin/python3 pipeline.py` (run from `src/`)

### What we did
Ran the entire pipeline end-to-end as a plain script (not Jupyter cells) to
confirm Step 1 holds up in the full context, not just in isolation.

### Result — confirmed good through Golden layer
- ✅ Bronze ingestion: live Open-Meteo weather + Airbnb CSVs
- ✅ All Silver transforms: listings, calendar, reviews, neighbourhoods, weather
- ✅ Silver CSVs exported to `exports/silver_csv/`
- ✅ SQLite load succeeded — `sql/airbnd.db` now contains: `fact_listings`,
  `fact_calendar`, `fact_reviews`, `dim_neighbourhoods`, `fact_weather`,
  `helper_reviews_aggregated`, `dim_availabilityAndWeather`, `golden_airbnb`
- ✅ Golden layer built: **9,600,962 rows** in `golden_airbnb`

This confirms the SQLite Golden layer is trustworthy as the source dbt
will model against in Step 2 — the Open-Meteo fix didn't break anything
downstream.

### Error hit — confirmed known Issue #2
```
File "src/pipeline.py", line 611, in export_golden_with_progress
    chunk.to_parquet(output_parquet, engine="pyarrow", index=False, append=True)
TypeError: __cinit__() got an unexpected keyword argument 'append'
```
Root cause: installed `pyarrow==21.0.0` removed the `append` kwarg from
`ParquetWriter` entirely — this isn't a deprecation warning, it's a hard
break. `pandas.DataFrame.to_parquet()` never supported true append-mode
writing; the original code relied on an old pyarrow behavior that no
longer exists.

**Not yet fixed** — pipeline crashes at the very last step (Parquet
export only; SQLite/Golden layer already written successfully beforehand).

### Next
- Fix Issue #2 (`pipeline.py:611`) using the chunked-collect-then-write
  pattern already drafted in `CLAUDE_MEMORY.md` Step 5: accumulate chunks
  in a list and call `pd.concat(chunks).to_parquet(...)` once at the end,
  instead of trying to append per-chunk.
- Then decide: fix this now (closes a real bug, quick win) vs. defer to
  focus on dbt (Step 2) since the Parquet export isn't on the dbt critical
  path — SQLite is what dbt-duckdb will read from.

---

## Step 2 (started) — dbt project scaffolding + first model
**Date:** 2026-06-20
**Location:** `airbnb_analytics/` (new dbt project, sibling to `src/` and `sql/`)

### What we did
- Installed `dbt-core==1.10.22` + `dbt-duckdb==1.10.0` into `venv/`
  (`venv/bin/pip install dbt-core dbt-duckdb`). Update available for both
  (1.11.x core, newer duckdb plugin) — not upgrading yet, avoiding moving
  parts while learning the basics.
- Scaffolded the project by hand (not `dbt init`, which is interactive and
  would hang under a scripted shell):
  - `airbnb_analytics/dbt_project.yml` — staging models materialize as
    `view`, marts as `table`.
  - `airbnb_analytics/profiles.yml` — local DuckDB file `dev.duckdb`,
    kept inside the project so `--profiles-dir .` works (same pattern the
    GitHub Actions job in Step 4 will use).
  - `models/staging/sources.yml` — defines `source('silver', 'listings')`
    pointing at the **existing Silver CSV** (`exports/silver_csv/silver_listings.csv`)
    via dbt-duckdb's `external_location` meta key + `read_csv_auto(...)`.
    This is the "DuckDB reads the CSVs directly, zero infra" approach from
    the plan — no need to migrate data into DuckDB first.
  - `models/staging/stg_listings.sql` — first staging model, straight
    passthrough select from the source.

### Errors hit
None — clean run. One warning, not an error:
```
WARNING: Configuration paths exist in your dbt_project.yml file which do
not apply to any resources.
- models.airbnb_analytics.marts
```
Expected: `dbt_project.yml` configures a `marts` folder materialization,
but no models exist in `models/marts/` yet. Harmless, will self-resolve
once the marts models are added later in Step 2.

### Verified
- `dbt debug --profiles-dir .` → all checks passed, DuckDB connection OK.
- `dbt run --profiles-dir .` → built `stg_listings` as a view in 0.16s.
- Queried `dev.duckdb` directly: `stg_listings` returns **26,304 rows**
  (matches the known Bronze listings count) with real data, e.g.
  `listing_id=15007, neighbourhood='Cape Town...', price=2315.0`.
- Confirms the source → staging plumbing is correct end-to-end before
  building out the remaining staging models and marts.

### Next
- Add remaining staging models: `stg_calendar`, `stg_reviews`,
  `stg_weather`, `stg_neighbourhoods` (one source + one model each,
  same pattern as `stg_listings`).
- Then marts: `dim_neighbourhoods`, `fact_listings`, `fact_calendar`,
  `golden_airbnb`.
- Then Step 3: dbt tests in `schema.yml` (not_null, unique,
  accepted_values on `room_type`, etc.)

---

## Step 2 (continued) — remaining staging models + a real data-quality catch
**Date:** 2026-06-20

### What we did
- Added the 4 remaining staging models the same way as `stg_listings`:
  `stg_calendar`, `stg_reviews`, `stg_neighbourhoods`, `stg_weather`, each
  with a matching entry in `models/staging/sources.yml` pointing at the
  Silver CSVs via `external_location` + `read_csv_auto`.
- `dbt run --profiles-dir .` → 4 of 5 built clean; `stg_reviews` failed.

### Error hit — DuckDB CSV strict-mode parsing failure
```
Invalid Input Error: Error when sniffing file ".../silver_reviews.csv".
It was not possible to automatically detect the CSV parsing dialect
```
`silver_reviews.csv` (183MB, free-text review comments) tripped DuckDB's
CSV dialect sniffer. Tried explicit `quote`/`escape`/`delim` params —
still failed strict-mode validation (something deep in the file doesn't
conform to RFC4180, even though pandas' more lenient C parser reads it
fine). Adding `strict_mode=false, ignore_errors=true` got it to build,
but silently dropped rows: **DuckDB loaded 648,312; pandas reads
651,109** from the same file — a ~0.43% silent data loss from
`ignore_errors`.

### Decision: switch `stg_reviews` off CSV, onto SQLite
Rather than accept silent row loss or keep tuning CSV parser flags with
uncertain payoff, attached the existing `sql/airbnd.db` (already loaded
cleanly by the same pandas pipeline) directly into the dbt-duckdb session:

- `airbnb_analytics/profiles.yml` — added `extensions: [sqlite]` and an
  `attach` block for `sql/airbnd.db` as alias `sqlite_db`, using DuckDB's
  `sqlite_scanner` extension.
- `stg_reviews.sql` rewritten to `select ... from sqlite_db.fact_reviews`
  instead of `{{ source('silver','reviews') }}` — no more CSV parsing at
  all for this table.
- Removed the now-unused `reviews` entry from `sources.yml`.

### Verified — and resolved a second-order question
After the fix, `stg_reviews` returned **649,125** rows — still short of
pandas' 651,109 read of the raw CSV. Traced this down rather than assuming
it was another bug:
- Queried `sql/airbnd.db` directly with `sqlite3` → `fact_reviews` already
  has 649,125 rows. So the gap exists upstream of dbt entirely, inside
  `pipeline.py`.
- Found it: `transform_reviews()` at `pipeline.py:329` does
  `df.drop_duplicates(subset=["review_id"])`. The raw Inside Airbnb data
  has ~1,984 duplicate `review_id` values; the pipeline already removes
  them intentionally. **649,125 is correct** — not a new issue.
- Lesson for the project: don't assume every count mismatch is a fresh
  bug — traced it to its source before "fixing" anything further.

### Current state of all 5 staging models
| model | rows | source |
|---|---|---|
| stg_listings | 26,304 | CSV (`read_csv_auto`) |
| stg_calendar | 9,600,962 | CSV (`read_csv_auto`) |
| stg_reviews | 649,125 | SQLite (`sqlite_db.fact_reviews`) |
| stg_neighbourhoods | 116 | CSV (`read_csv_auto`) |
| stg_weather | 555 | CSV (`read_csv_auto`) |

### Next
- Marts layer: `dim_neighbourhoods`, `fact_listings`, `fact_calendar`,
  `golden_airbnb`.
- Step 3: dbt tests in `schema.yml`.

---

## Step 2 (completed) — marts layer, ported from sql/golden.sql
**Date:** 2026-06-20

### What we did
Ported the existing raw-SQL Golden layer (`sql/golden.sql`, which ran
against SQLite) into dbt models, preserving the exact same join logic:
- `models/intermediate/int_reviews_aggregated.sql` — reviews aggregated
  per listing, 2023-01-01 to 2025-07-31 window (was a SQLite view).
- `models/intermediate/int_availability_weather.sql` — calendar joined
  to weather by date (was a SQLite view).
- `models/marts/dim_neighbourhoods.sql`, `fact_listings.sql`,
  `fact_calendar.sql` — thin passthroughs from staging, materialized as
  tables.
- `models/marts/golden_airbnb.sql` — `fact_listings` left-joined to both
  intermediate models, same shape as the original `CREATE TABLE
  golden_airbnb AS SELECT ...` in `sql/golden.sql`.
- Added `intermediate:` materialization config (`view`) to
  `dbt_project.yml`, alongside existing `staging`/`marts` config — this
  also resolved the earlier "unused configuration paths: marts" warning.

### Errors hit
None. `dbt run --profiles-dir .` built all 11 models (7 views, 4 tables)
in 12.6s, zero errors.

### Verified
- Row count match: dbt's `golden_airbnb` = **9,600,962** rows — identical
  to the original SQLite `golden.sql` output, queried side-by-side in the
  same DuckDB session (`sqlite_db.golden_airbnb` vs `main.golden_airbnb`).
- Spot-checked joined columns (`total_reviews`, `temp`) are populated
  correctly for a sample listing.
- This confirms the dbt port is a faithful, verified replacement for the
  original raw-SQL pipeline step — not just "it ran without error."

### Project structure so far
```
airbnb_analytics/
├── dbt_project.yml
├── profiles.yml          (DuckDB + SQLite attach for fact_reviews)
├── dev.duckdb            (local dev database, gitignore this)
└── models/
    ├── staging/
    │   ├── sources.yml
    │   ├── stg_listings.sql
    │   ├── stg_calendar.sql
    │   ├── stg_reviews.sql       (reads SQLite, not CSV — see above)
    │   ├── stg_neighbourhoods.sql
    │   └── stg_weather.sql
    ├── intermediate/
    │   ├── int_reviews_aggregated.sql
    │   └── int_availability_weather.sql
    └── marts/
        ├── dim_neighbourhoods.sql
        ├── fact_listings.sql
        ├── fact_calendar.sql
        └── golden_airbnb.sql
```

### Next
- **Step 3:** dbt tests — `schema.yml` with `not_null`, `unique`,
  `accepted_values` on `room_type`, etc. per the plan in
  `CLAUDE_MEMORY.md`.
- Should add `.gitignore` for `dev.duckdb`, `target/`, `logs/` before
  Step 4 (git init + GitHub Actions).

---

## Step 3 (completed) — dbt tests
**Date:** 2026-06-20

### What we did
- Added `models/staging/schema.yml` and `models/marts/schema.yml` with
  generic tests (`not_null`, `unique`, `accepted_values`) on every model.
- Added a custom singular test, `tests/assert_price_positive.sql` —
  fails if any `fact_listings` row has `price <= 0` (per the original
  `CLAUDE_MEMORY.md` plan).
- Before writing the `room_type` `accepted_values` test, queried the real
  data instead of trusting the plan's draft list — found a 4th value
  (`Hotel room`) that the original plan's `['Entire home/apt', 'Private
  room', 'Shared room']` would have missed, causing a false-positive test
  failure on day one. Used all 4 real values.

### Errors hit — two real, one self-inflicted

**1. Real data-quality finding:** `not_null` on `price` failed for
`stg_listings`, `fact_listings`, and `golden_airbnb` (4,624 / 26,304
listings, fanning out to 1,687,760 rows in the denormalized
`golden_airbnb`). Investigated rather than loosening the test blindly:
- Confirmed in `pipeline.py:215-220` (`transform_listings`) — price is
  parsed from `$X,XXX.XX` strings with no `fillna`; NULL stays NULL when
  the source has no price. Not a parsing bug.
- Checked whether these are likely inactive/delisted listings: null-price
  listings average **0.26** `reviews_per_month` vs **0.70** overall (~3x
  lower) — consistent with that hypothesis.
- **Decision:** did not fabricate data with `fillna(0)` to force the test
  to pass. Downgraded these 3 tests to `severity: warn` with the finding
  documented inline in `schema.yml`, so the test still surfaces the
  pattern on every run without blocking CI over data Inside Airbnb itself
  doesn't have.
- Also explicitly excluded `fact_calendar.price` from the custom
  `assert_price_positive` test: that column is **entirely NULL** for this
  dataset (`has_price` is always 0) — Inside Airbnb's Cape Town calendar
  export doesn't include per-night pricing at all. Confirmed via
  `transform_calendar()` logic, not a bug.

**2. Self-inflicted, caught before it caused a false failure:** the
original `CLAUDE_MEMORY.md` draft test only listed 3 `room_type` values.
Queried `stg_listings` first — there are 4 (`Hotel room` included).
Used the real list.

**3. dbt 1.10 deprecation warning:** `accepted_values` tests using
top-level `values:` triggered
`MissingArgumentsPropertyInGenericTestDeprecation`. Fixed by nesting
under `arguments:` (the newer dbt syntax) — confirmed with
`--show-all-deprecations` that this fully resolved it.

### Verified
`dbt test --profiles-dir .` → **25 tests: 22 PASS, 3 WARN (the
documented price-NULL finding), 0 ERROR**, no deprecation warnings.

### Next
- Add `.gitignore` (`dev.duckdb`, `target/`, `logs/`, `venv/`) before
  Step 4.
- **Step 4:** `git init`, then GitHub Actions CI/CD workflow
  (`.github/workflows/dbt_ci.yml`) running `dbt build --profiles-dir .`
  on push/PR.

---

## Step 4 (started) — CI data strategy decision + fixing the deferred Issue #2
**Date:** 2026-06-20

### Decision: CI runs the full pipeline from scratch
Before writing the GitHub Actions workflow, hit a real architecture
question: none of the data can ever be committed to git
(`sql/airbnd.db` is 2.5GB, `exports/silver_csv/` is 541MB — GitHub
rejects files over 100MB anyway). Considered three options: (1) full
pipeline run in CI, (2) small committed seed CSVs for CI-only testing,
(3) `dbt compile`-only with no real data. **Chose (1)** — CI will run
`pipeline.py` from scratch on every push (downloads real Inside Airbnb +
Open-Meteo data, builds SQLite), then runs `dbt build` against it. Most
realistic demonstration of a reproducible pipeline; trade-off is slower
CI runs and a dependency on Inside Airbnb / Open-Meteo being reachable.

### This made Issue #2 blocking, not optional
Deferring the Parquet export bug (`pipeline.py:611`, `append=True`
removed by pyarrow) was fine when we only cared about the SQLite output.
But if CI runs the **whole** `pipeline.py` script, that crash at the very
last line would fail the entire CI job — even though everything dbt
needs (SQLite) was already written successfully before it. Fixed it now.

### What we did — fixing the Parquet export
Rewrote `export_golden_with_progress()` (`pipeline.py:584`) to use
`pyarrow.parquet.ParquetWriter` directly instead of
`chunk.to_parquet(..., append=True)`, writing one row group per chunk
without holding the full 9.6M-row table in memory.

### Errors hit
First attempt (no explicit schema) failed on chunk ~150 of 193:
```
ValueError: Table schema does not match schema used to create file:
... total_reviews: null  (chunk's inferred type)
vs  total_reviews: double  (file's locked-in type from chunk 1)
```
Root cause: `golden_airbnb`'s review columns
(`total_reviews`, `avg_comment_length`, `first_review_date`,
`last_review_date`) come from a `LEFT JOIN` — some 50k-row chunks happen
to be **entirely NULL** in those columns (no listings in that chunk had
matching reviews). pyarrow infers an all-NULL column as type `null`,
which conflicts with the `double`/`string` type the first chunk locked
into the `ParquetWriter`'s schema.

**Fix:** defined an explicit `pyarrow.schema(...)` for all 29
`golden_airbnb` columns and passed it to every
`pyarrow.Table.from_pandas(chunk, schema=golden_schema, ...)` call, so
column types are fixed regardless of a chunk's NULL content.

### Verified
Ran the fixed export function standalone against the existing
9,600,962-row `golden_airbnb` (didn't need to re-run the whole pipeline
— just this function against the SQLite DB already on disk):
- All 193 chunks (50k rows each) wrote without error.
- Output Parquet: **9,600,962 rows, 193 row groups** — exact match.
- Spot-checked readback with `pd.read_parquet()`: data intact.
- Sample CSV: exactly 100,000 rows as designed.

### Next
- `.gitignore` additions for `dev.duckdb`, `target/`, `logs/`.
- `git init` the project.
- Write `.github/workflows/dbt_ci.yml`: checkout → install
  `requirements.txt` (+ pyarrow, tqdm, dbt-core, dbt-duckdb) → run
  `pipeline.py` → `dbt build --profiles-dir .` in `airbnb_analytics/`.

---

## Step 4 (completed) — git init, CI workflow, hardcoded-path fix, first commit
**Date:** 2026-06-21

### What we did
- Fixed `requirements.txt` (root) — it previously listed
  `sqlite3==0.0.1`, which would fail `pip install` in CI: `sqlite3` is a
  Python stdlib module, not a pip package. Replaced with the actual
  pipeline dependencies (`pandas`, `numpy`, `requests`, `pyarrow`,
  `tqdm`, `ipython`), pinned to versions confirmed installed in `venv/`.
- Added `airbnb_analytics/requirements.txt` for `dbt-core` + `dbt-duckdb`.
- Updated `.gitignore`: excluded `exports/` (541MB), `sql/airbnd.db`
  (2.5GB), `*.duckdb`, `*.db-journal`, dbt's `target/`/`dbt_packages/`,
  `airbnb_analytics/.user.yml` (dbt's anonymous tracking ID — not project
  content), and `.claude/` (local tooling config).
- **Caught before it became a CI failure:** `models/staging/sources.yml`
  and `profiles.yml` had hardcoded absolute paths
  (`/Users/tuelopricesetshedi/Documents/Airbnb_case_study/...`). Worked
  locally, would have broken instantly in GitHub Actions (different
  filesystem layout entirely). Converted both to paths relative to the
  `airbnb_analytics/` working directory (`../exports/...`,
  `../sql/airbnd.db`) and re-ran `dbt build` to confirm the relative
  paths produce identical results (33 PASS / 3 WARN / 0 ERROR).
- `git init`, then one commit covering the full dbt layer, CI workflow,
  and pipeline fixes (Open-Meteo + Parquet export). Excluded everything
  in `.gitignore` correctly — verified with `git add -A --dry-run`
  before committing for real.
- Wrote `.github/workflows/dbt_ci.yml`: checkout → install both
  requirements files → run `pipeline.py` from `src/` → `dbt build
  --profiles-dir .` from `airbnb_analytics/`. Triggers on `push` and
  `pull_request`.

### Verified — full CI dry-run, end to end, locally
Rather than push and hope, simulated exactly what the workflow will do:
1. Deleted nothing pre-emptively, just re-ran `pipeline.py` from scratch
   (re-downloads Inside Airbnb + Open-Meteo data, rebuilds
   `sql/airbnd.db`) — **completed with exit code 0**, no crashes,
   including the Parquet export step that used to fail.
2. Deleted `dev.duckdb` and re-ran `dbt build --profiles-dir .` against
   the freshly regenerated data — **33 PASS, 3 WARN (the documented
   price-NULL finding), 0 ERROR** — identical result to every prior run.

This is the first time the full pipeline has ever run start-to-finish
without manual intervention. Confident the GitHub Actions workflow will
behave the same way once pushed.

### Note for next session
Git auto-detected commit identity as `Tuelo Price Setshedi
<tuelopricesetshedi@Mac.lan>` (no global git config set). Fine for local
commits; set `git config --global user.name` / `user.email` before
pushing to a real GitHub remote, or commits will carry that placeholder.

### Next
- Push to a GitHub remote and watch the Actions run for real (currently
  only verified locally).
- Optional follow-ups once Step 4 lands: branch protection requiring the
  CI check to pass before merge; a badge in a README; Step 5 in the
  original plan (Airflow/Prefect orchestration) as the next skill-gap
  closer beyond GitHub Actions.

---

## Environment notes (terminal connection)
- Project root: `/Users/tuelopricesetshedi/Documents/Airbnb_case_study`
- Python env: `venv/` already exists in project root (Python 3.9).
  Always activate it (`source venv/bin/activate`) or call
  `venv/bin/python3` / `venv/bin/pip` directly — system Python lacks
  project dependencies like `requests`.
- This directory is **not** a git repo yet — needed before GitHub Actions
  CI/CD (Step 4) can run on push.
