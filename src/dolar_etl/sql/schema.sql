CREATE TABLE IF NOT EXISTS cotizaciones (
    casa        TEXT NOT NULL,
    fecha       TEXT NOT NULL,                         -- ISO date, YYYY-MM-DD
    compra      REAL,
    venta       REAL NOT NULL CHECK (venta > 0),
    spread      REAL,
    spread_pct  REAL,
    loaded_at   TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (casa, fecha)
) WITHOUT ROWID;

CREATE TABLE IF NOT EXISTS pipeline_runs (
    run_id          INTEGER PRIMARY KEY AUTOINCREMENT,
    run_at          TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    status          TEXT NOT NULL,                     -- success | partial | failed
    rows_extracted  INTEGER,
    rows_dropped    INTEGER,
    rows_loaded     INTEGER,
    warnings        INTEGER,
    failed_casas    TEXT,
    duration_s      REAL,
    error           TEXT
);
