"""Load: idempotent upserts into SQLite plus a run log, then (re)build the analytics views."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd

from . import config

COLUMNS = ["casa", "fecha", "compra", "venta", "spread", "spread_pct"]

UPSERT_SQL = """
INSERT INTO cotizaciones (casa, fecha, compra, venta, spread, spread_pct)
VALUES (?, ?, ?, ?, ?, ?)
ON CONFLICT (casa, fecha) DO UPDATE SET
    compra     = excluded.compra,
    venta      = excluded.venta,
    spread     = excluded.spread,
    spread_pct = excluded.spread_pct,
    loaded_at  = CURRENT_TIMESTAMP
"""


def connect(db_path: Path | str | None = None) -> sqlite3.Connection:
    path = Path(db_path) if db_path else config.DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    return sqlite3.connect(path)


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript((config.SQL_DIR / "schema.sql").read_text(encoding="utf-8"))
    conn.executescript((config.SQL_DIR / "views.sql").read_text(encoding="utf-8"))
    conn.commit()


def last_dates(conn: sqlite3.Connection) -> dict[str, str]:
    """Most recent loaded date per casa (drives the incremental load)."""
    rows = conn.execute("SELECT casa, MAX(fecha) FROM cotizaciones GROUP BY casa").fetchall()
    return {casa: fecha for casa, fecha in rows}


def upsert(conn: sqlite3.Connection, df: pd.DataFrame) -> int:
    """Insert new rows and update existing ones. Running it twice changes nothing."""
    if df.empty:
        return 0
    subset = df[COLUMNS]
    clean_subset = subset.astype(object).where(subset.notna(), None)
    rows = list(clean_subset.itertuples(index=False, name=None))
    with conn:  # one transaction: all rows or none
        conn.executemany(UPSERT_SQL, rows)
    return len(rows)


def log_run(
    conn: sqlite3.Connection,
    *,
    status: str,
    rows_extracted: int = 0,
    rows_dropped: int = 0,
    rows_loaded: int = 0,
    warnings: int = 0,
    failed_casas: str = "",
    duration_s: float = 0.0,
    error: str | None = None,
) -> None:
    with conn:
        conn.execute(
            """
            INSERT INTO pipeline_runs
                (status, rows_extracted, rows_dropped, rows_loaded, warnings,
                 failed_casas, duration_s, error)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                status,
                rows_extracted,
                rows_dropped,
                rows_loaded,
                warnings,
                failed_casas,
                round(duration_s, 2),
                error,
            ),
        )

