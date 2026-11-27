"""Central configuration. Paths can be moved with the DOLAR_ETL_HOME environment variable."""

from __future__ import annotations

import os
from pathlib import Path

# Source: public, key-less API with daily history per exchange-rate type ("casa").
API_BASE_URL = "https://api.argentinadatos.com/v1/cotizaciones/dolares"
CASAS = ("oficial", "blue", "bolsa", "contadoconliqui", "mayorista", "cripto")

ROOT = Path(os.getenv("DOLAR_ETL_HOME", Path.cwd()))
RAW_DIR = ROOT / "data" / "raw"
DB_PATH = ROOT / "data" / "dolar.db"
REPORTS_DIR = ROOT / "reports"
SQL_DIR = Path(__file__).parent / "sql"

REQUEST_TIMEOUT = 30  # seconds
LOOKBACK_DAYS = 7  # incremental loads re-process the last N days to catch late corrections
MAX_STALENESS_DAYS = 5  # warn if a series has no data newer than this
OUTLIER_DAILY_CHANGE_PCT = 25.0  # warn on day-over-day moves bigger than this
