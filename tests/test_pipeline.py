import sqlite3

import requests
from sample import FakeSession, make_records, payloads_from

from dolar_etl import extract, pipeline, report


def _run(tmp_path, payloads, **kwargs):
    return pipeline.run(
        casas=list(payloads),
        db_path=tmp_path / "t.db",
        raw_dir=tmp_path / "raw",
        session=FakeSession(payloads),
        **kwargs,
    )


def test_end_to_end_is_idempotent(tmp_path):
    payloads = payloads_from(make_records())
    first = _run(tmp_path, payloads)
    second = _run(tmp_path, payloads)

    assert first["status"] == "success"
    assert first["rows_loaded"] == 6
    assert second["rows_loaded"] == 6  # lookback re-processes recent days...
    conn = sqlite3.connect(tmp_path / "t.db")
    assert conn.execute("SELECT COUNT(*) FROM cotizaciones").fetchone()[0] == 6  # ...no dupes
    assert conn.execute("SELECT COUNT(*) FROM pipeline_runs").fetchone()[0] == 2


def test_partial_run_is_recorded(tmp_path):
    payloads = payloads_from(make_records())
    payloads["blue"] = requests.ConnectionError("down")
    result = _run(tmp_path, payloads)
    assert result["status"] == "partial"
    assert result["failed_casas"] == "blue"


def test_failed_run_is_logged_and_raised(tmp_path):
    payloads = {"oficial": requests.Timeout("slow")}
    try:
        _run(tmp_path, payloads)
    except extract.ExtractionError:
        pass
    else:
        raise AssertionError("expected ExtractionError")
    conn = sqlite3.connect(tmp_path / "t.db")
    status, error = conn.execute("SELECT status, error FROM pipeline_runs").fetchone()
    assert status == "failed"
    assert "No data extracted" in error


def test_report_is_generated(tmp_path):
    _run(tmp_path, payloads_from(make_records()))
    path = report.generate(db_path=tmp_path / "t.db", out_dir=tmp_path / "reports")
    text = path.read_text(encoding="utf-8")
    assert "# Exchange-rate report" in text
    assert "## Latest quotes" in text
    assert "blue" in text
