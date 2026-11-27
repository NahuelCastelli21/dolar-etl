"""Extract: download quotes from the API and keep an untouched raw copy of every response."""

from __future__ import annotations

import json
import logging
from datetime import date
from pathlib import Path

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from . import config

log = logging.getLogger(__name__)


class ExtractionError(RuntimeError):
    """Raised when no data could be extracted at all."""


def build_session() -> requests.Session:
    """HTTP session with retries and exponential backoff for transient failures."""
    retry = Retry(
        total=4,
        backoff_factor=1.5,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=("GET",),
    )
    session = requests.Session()
    session.mount("https://", HTTPAdapter(max_retries=retry))
    session.headers.update({"User-Agent": "dolar-etl/0.1 (portfolio project)"})
    return session


def fetch_casa(casa: str, session: requests.Session) -> list[dict]:
    """Download the full history of one exchange-rate type."""
    url = f"{config.API_BASE_URL}/{casa}"
    response = session.get(url, timeout=config.REQUEST_TIMEOUT)
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload, list) or not payload:
        raise ValueError(f"Unexpected or empty payload for '{casa}'")
    return payload


def save_raw(casa: str, payload: list[dict], raw_dir: Path | None = None) -> Path:
    """Persist the raw response (bronze layer) so any run can be audited or replayed."""
    target = Path(raw_dir) if raw_dir else config.RAW_DIR
    target.mkdir(parents=True, exist_ok=True)
    path = target / f"{casa}_{date.today().isoformat()}.json"
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return path


def extract_all(
    casas: list[str] | None = None,
    session: requests.Session | None = None,
    raw_dir: Path | None = None,
) -> tuple[list[dict], list[str]]:
    """Fetch every requested series. One failing series does not abort the run.

    Returns (records, failed_casas). Raises ExtractionError only if nothing was extracted.
    """
    session = session or build_session()
    records: list[dict] = []
    failed: list[str] = []
    for casa in casas or config.CASAS:
        try:
            payload = fetch_casa(casa, session)
        except (requests.RequestException, ValueError) as exc:
            log.error("Extraction failed for %s: %s", casa, exc)
            failed.append(casa)
            continue
        save_raw(casa, payload, raw_dir)
        records.extend({**item, "casa": item.get("casa", casa)} for item in payload)
        log.info("Extracted %d rows for %s", len(payload), casa)
    if not records:
        raise ExtractionError(f"No data extracted. Failed series: {failed}")
    return records, failed
