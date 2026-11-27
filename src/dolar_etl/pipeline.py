"""Orchestration and CLI: extract -> transform -> validate -> load."""

from __future__ import annotations

import argparse
import logging
import time
from pathlib import Path

import requests

from . import config, extract, load, transform, validate

log = logging.getLogger("dolar_etl")


def run(
    casas: list[str] | None = None,
    full: bool = False,
    db_path: Path | str | None = None,
    raw_dir: Path | None = None,
    session: requests.Session | None = None,
) -> dict:
    """Run the whole pipeline once and return the run metrics.

    Every run (even a failed one) is recorded in the pipeline_runs table.
    """
    started = time.monotonic()
    conn = load.connect(db_path)
    metrics = {
        "rows_extracted": 0,
        "rows_dropped": 0,
        "rows_loaded": 0,
        "warnings": 0,
        "failed_casas": "",
    }
    try:
        load.init_db(conn)

        records, failed = extract.extract_all(casas, session, raw_dir)
        metrics["rows_extracted"] = len(records)
        metrics["failed_casas"] = ",".join(failed)

        df = transform.clean(records)
        metrics["rows_dropped"] = len(records) - len(df)

        report = validate.validate(df)
        for warning in report.warnings:
            log.warning("Data quality: %s", warning)
        metrics["warnings"] = len(report.warnings)
        report.raise_if_failed()

        if not full:
            df = transform.incremental_filter(df, load.last_dates(conn), config.LOOKBACK_DAYS)

        metrics["rows_loaded"] = load.upsert(conn, df)
        status = "partial" if failed else "success"
        load.log_run(conn, status=status, duration_s=time.monotonic() - started, **metrics)
        log.info("Run finished (%s): %s", status, metrics)
        return {"status": status, **metrics}
    except Exception as exc:
        load.log_run(
            conn, status="failed", error=str(exc), duration_s=time.monotonic() - started, **metrics
        )
        raise
    finally:
        conn.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="dolar-etl", description="ETL pipeline for Argentine exchange rates."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    run_cmd = sub.add_parser("run", help="extract, validate and load the data")
    run_cmd.add_argument("--casas", nargs="+", help=f"series to load (default: {config.CASAS})")
    run_cmd.add_argument("--full", action="store_true", help="reload the full history")
    run_cmd.add_argument("--db", type=Path, help="SQLite file (default: data/dolar.db)")

    report_cmd = sub.add_parser("report", help="build reports/summary.md and chart")
    report_cmd.add_argument("--db", type=Path, help="SQLite file (default: data/dolar.db)")
    report_cmd.add_argument("--out", type=Path, help="output folder (default: reports/)")

    dash_cmd = sub.add_parser("dashboard", help="build reports/dashboard.html (executive view)")
    dash_cmd.add_argument("--db", type=Path, help="SQLite file (default: data/dolar.db)")
    dash_cmd.add_argument("--out", type=Path, help="output folder (default: reports/)")
    dash_cmd.add_argument("--author", default="", help="name shown in the footer")
    dash_cmd.add_argument("--repo", default="", help="https URL of the repository (footer link)")
    dash_cmd.add_argument(
        "--years", type=int, default=5, help="years of history to embed (0 = all)"
    )

    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-7s %(message)s")

    try:
        if args.command == "run":
            run(casas=args.casas, full=args.full, db_path=args.db)
        elif args.command == "dashboard":
            from . import dashboard

            path = dashboard.generate(
                db_path=args.db,
                out_dir=args.out,
                years=args.years,
                author=args.author,
                repo_url=args.repo,
            )
            log.info("Dashboard written to %s", path)
        else:
            from . import report

            path = report.generate(db_path=args.db, out_dir=args.out)
            log.info("Report written to %s", path)
    except (extract.ExtractionError, validate.DataQualityError) as exc:
        log.error("Pipeline failed: %s", exc)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

