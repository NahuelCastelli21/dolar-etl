# dolar-etl

[![CI](https://github.com/<your-user>/dolar-etl/actions/workflows/ci.yml/badge.svg)](https://github.com/<your-user>/dolar-etl/actions/workflows/ci.yml)
[![Daily ETL](https://github.com/<your-user>/dolar-etl/actions/workflows/etl.yml/badge.svg)](https://github.com/<your-user>/dolar-etl/actions/workflows/etl.yml)

An end-to-end, production-style **ETL pipeline** for Argentine exchange rates. It pulls the daily history of several USD rates (official, blue, MEP, CCL...) from a public API, validates it, loads it into a SQLite warehouse, exposes the analytics as SQL views and publishes a report. A GitHub Action runs it every day and commits the refreshed data.

> **Business question:** how wide is the gap ("brecha") between the official rate and the parallel ones, and how is it moving?

## Architecture

```mermaid
flowchart LR
    A[Public API] -->|extract + retries| B[(data/raw<br/>JSON snapshots)]
    B --> C[transform<br/>types, dedup, spread]
    C --> D{validate<br/>hard / soft rules}
    D -->|errors| X[run fails, logged]
    D -->|ok| E[(SQLite<br/>cotizaciones)]
    E --> F[SQL views<br/>gap, returns, monthly]
    F --> G[report.md + dashboard.html]
    H[GitHub Actions<br/>daily cron] -.-> A
    H -.->|commits| G
```

## Design decisions

| Topic | What I did | Why |
|---|---|---|
| **Idempotency** | `INSERT ... ON CONFLICT DO UPDATE` on `(casa, fecha)` | Re-running never duplicates rows and picks up source corrections. |
| **Incremental load** | Loads only rows newer than the last loaded date per series, minus a 7-day lookback | Cheap daily runs, but late corrections are still caught. `--full` reloads everything. |
| **Raw layer** | Every API response is saved untouched under `data/raw/` | Runs can be audited and replayed without hitting the API again. |
| **Data quality** | *Hard* rules stop the load (duplicate keys, future dates, non-positive prices). *Soft* rules only warn (stale series, buy > sell, jumps > 25%) | Argentina has real devaluations, so a big jump is something to review, not to reject. |
| **Resilience** | HTTP retries with backoff; one failing series does not abort the run (status `partial`) | Partial data is better than no data, as long as it is visible. |
| **Observability** | Each run (success, partial or failed) is stored in `pipeline_runs` | You can answer "did it run, how much did it load, did it fail?" with a query. |
| **Logic in SQL** | Gap, daily returns and moving averages are views using window functions | Any BI tool can reuse them; the Python stays thin. |
| **Testability** | HTTP session is injected, so tests need no network | 28 tests cover extract, transform, validate, load and the full pipeline. |

## Executive dashboard

`python -m dolar_etl dashboard --author "Your Name" --repo "https://github.com/<your-user>/dolar-etl"`
builds `reports/dashboard.html`: a single self-contained file (no CDN, no server) with the headline gap,
four rate tiles with 30-day change, gap and price charts with a period filter, monthly averages and a
live health panel of the pipeline itself. Light and dark themes, tooltips, keyboard navigation and a
table view for accessibility. The daily GitHub Action regenerates it with fresh data.

## Quickstart

```bash
git clone https://github.com/<your-user>/dolar-etl.git
cd dolar-etl
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

python -m dolar_etl run        # extract -> validate -> load into data/dolar.db
python -m dolar_etl report     # writes reports/summary.md and reports/gap.png
python -m dolar_etl dashboard  # writes reports/dashboard.html (open it in your browser)
pytest -q                      # run the tests
```

Useful flags: `run --casas blue oficial`, `run --full`, `run --db other.db`.

## Data model

| Object | Type | Description |
|---|---|---|
| `cotizaciones` | table | One row per `(casa, fecha)`: buy, sell, spread, spread %. |
| `pipeline_runs` | table | One row per execution: status, rows extracted/dropped/loaded, warnings, duration, error. |
| `v_ultima_cotizacion` | view | Latest quote per series. |
| `v_brecha` | view | Premium of each rate over the official one, same day. |
| `v_retornos` | view | Daily return and 7-observation moving average. |
| `v_mensual` | view | Monthly average, min, max per series. |

Example query:

```sql
-- Months where the blue gap was the widest
SELECT mes, ROUND(AVG(brecha_pct), 1) AS avg_gap
FROM (SELECT SUBSTR(fecha, 1, 7) AS mes, brecha_pct FROM v_brecha WHERE casa = 'blue')
GROUP BY mes ORDER BY avg_gap DESC LIMIT 5;
```

## Project structure

```
src/dolar_etl/
  config.py      paths, API url, thresholds
  extract.py     HTTP session with retries, raw snapshots
  transform.py   typing, cleaning, dedup, spread, incremental filter
  validate.py    hard and soft data-quality rules
  load.py        idempotent upserts and run log
  report.py      Markdown summary + matplotlib chart
  dashboard.py   executive dashboard (self-contained HTML, data embedded as JSON)
  dashboard_template.html   markup, styles and inline-SVG charts
  pipeline.py    orchestration and CLI
  sql/           schema.sql and views.sql
tests/           pytest suite (no network required)
.github/workflows/
  ci.yml         ruff + pytest on every push
  etl.yml        daily scheduled run that commits data/dolar.db and reports/
```

## Limitations and next steps

- SQLite keeps things simple and portable; for larger volumes I would move to DuckDB or Postgres.
- Orchestration is a cron in GitHub Actions; Prefect or Airflow would add retries per task and backfills.
- The views could be modelled with dbt, with tests on the models.
- Serve the views through a BI tool or an API instead of a static file.
