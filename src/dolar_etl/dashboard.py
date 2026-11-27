"""Executive dashboard: one self-contained HTML file built from the SQL views.

No CDN, no build step, no network: the data is embedded as JSON and drawn with inline SVG, so the
file opens anywhere (and is easy to screenshot for a presentation or a LinkedIn post).
"""

from __future__ import annotations

import json
import sqlite3
from datetime import date, datetime, timezone
from pathlib import Path

import pandas as pd

from . import config

LABELS = {
    "oficial": "Oficial",
    "blue": "Blue",
    "bolsa": "MEP",
    "contadoconliqui": "CCL",
    "mayorista": "Mayorista",
    "cripto": "Cripto",
}
# Colour follows the entity, never its rank: these slots are fixed (see dataviz palette).
GAP_ORDER = ("blue", "bolsa", "contadoconliqui")
TILE_ORDER = ("oficial", "blue", "bolsa", "contadoconliqui")
SPARK_POINTS = 30
MONTHS_SHOWN = 12


def _num(value) -> float | None:
    return None if value is None or pd.isna(value) else round(float(value), 2)


def _pivot(df: pd.DataFrame, value: str, casas: tuple[str, ...]) -> dict:
    """Wide, JSON-friendly layout: shared dates + one aligned array per series."""
    wide = df.pivot(index="fecha", columns="casa", values=value).sort_index()
    keep = [c for c in casas if c in wide.columns and wide[c].notna().any()]
    wide = wide[keep].dropna(how="all")
    return {
        "dates": wide.index.tolist(),
        "series": [
            {"key": c, "name": LABELS.get(c, c), "values": [_num(v) for v in wide[c]]}
            for c in keep
        ],
    }


def _change(history: pd.DataFrame, casa: str, days: int = 30) -> float | None:
    group = history[history["casa"] == casa].sort_values("fecha")
    if group.empty:
        return None
    dates = pd.to_datetime(group["fecha"])
    cutoff = dates.iloc[-1] - pd.Timedelta(days=days)
    past = group[dates <= cutoff]
    if past.empty:
        return None
    return round((group.iloc[-1]["venta"] / past.iloc[-1]["venta"] - 1) * 100, 2)


def build_payload(
    conn: sqlite3.Connection, years: int, author: str, repo_url: str
) -> dict:
    latest = pd.read_sql("SELECT * FROM v_ultima_cotizacion", conn)
    if latest.empty:
        raise SystemExit("The database is empty: run `dolar-etl run` first.")
    history = pd.read_sql("SELECT casa, fecha, venta FROM cotizaciones", conn)
    gap_all = pd.read_sql("SELECT fecha, casa, brecha_pct FROM v_brecha", conn)

    last_date = latest["fecha"].max()
    since = (date.fromisoformat(last_date).replace(year=date.fromisoformat(last_date).year - years)
             if years else date(1900, 1, 1)).isoformat()
    history = history[history["fecha"] >= since]
    gap = gap_all[gap_all["fecha"] >= since]

    tiles = []
    for casa in TILE_ORDER:
        row = latest[latest["casa"] == casa]
        if row.empty:
            continue
        r = row.iloc[0]
        spark = history[history["casa"] == casa].sort_values("fecha")["venta"].tail(SPARK_POINTS)
        tiles.append(
            {
                "key": casa,
                "name": LABELS.get(casa, casa),
                "venta": _num(r["venta"]),
                "fecha": r["fecha"],
                "change30": _change(history, casa),
                "spark": [_num(v) for v in spark],
            }
        )

    gap_chart = _pivot(gap, "brecha_pct", GAP_ORDER)
    hero_key = next((s["key"] for s in gap_chart["series"] if s["key"] == "blue"), None) or (
        gap_chart["series"][0]["key"] if gap_chart["series"] else None
    )

    hero = None
    monthly: list[dict] = []
    if hero_key:
        series = gap_all[gap_all["casa"] == hero_key].sort_values("fecha")
        current = float(series.iloc[-1]["brecha_pct"])
        cutoff = pd.to_datetime(series.iloc[-1]["fecha"]) - pd.Timedelta(days=30)
        past = series[pd.to_datetime(series["fecha"]) <= cutoff]
        hero = {
            "key": hero_key,
            "name": LABELS.get(hero_key, hero_key),
            "value": round(current, 1),
            "fecha": series.iloc[-1]["fecha"],
            "delta_pp": (
                None
                if past.empty
                else round(current - float(past.iloc[-1]["brecha_pct"]), 1)
            ),
        }
        series = series.assign(mes=series["fecha"].str[:7])
        monthly_df = series.groupby("mes")["brecha_pct"].mean().tail(MONTHS_SHOWN)
        monthly = [{"mes": m, "value": round(float(v), 1)} for m, v in monthly_df.items()]

    prices = _pivot(history, "venta", ("oficial", "blue"))

    runs = pd.read_sql("SELECT * FROM pipeline_runs ORDER BY run_id DESC", conn)
    totals = conn.execute(
        "SELECT COUNT(*), COUNT(DISTINCT casa), MIN(fecha) FROM cotizaciones"
    ).fetchone()
    pipeline = {"rows": totals[0], "series": totals[1], "since": totals[2], "runs": len(runs)}
    if not runs.empty:
        last = runs.iloc[0]
        pipeline.update(
            status=str(last["status"]),
            run_at=str(last["run_at"]),
            rows_loaded=int(last["rows_loaded"] or 0),
            warnings=int(last["warnings"] or 0),
            duration_s=float(last["duration_s"] or 0),
            ok_pct=round(100 * (runs["status"] == "success").mean()),
        )

    return {
        "last_date": last_date,
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "author": author,
        "repo_url": repo_url,
        "hero": hero,
        "tiles": tiles,
        "gap": gap_chart,
        "prices": prices,
        "monthly": monthly,
        "pipeline": pipeline,
    }


def generate(
    db_path: Path | str | None = None,
    out_dir: Path | str | None = None,
    years: int = 5,
    author: str = "",
    repo_url: str = "",
) -> Path:
    db = Path(db_path) if db_path else config.DB_PATH
    out = Path(out_dir) if out_dir else config.REPORTS_DIR
    out.mkdir(parents=True, exist_ok=True)

    with sqlite3.connect(db) as conn:
        payload = build_payload(conn, years, author, repo_url)

    # "</" would end the <script> block early, so it is escaped inside the JSON.
    data = json.dumps(payload, ensure_ascii=False, allow_nan=False).replace("</", "<\\/")
    template = (Path(__file__).parent / "dashboard_template.html").read_text(encoding="utf-8")
    html = template.replace("__DATA__", data)
    path = out / "dashboard.html"
    path.write_text(html, encoding="utf-8")
    return path

