"""Reporting: read the analytics views and publish a Markdown summary plus a chart."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from . import config

CHART_CASAS = ("blue", "contadoconliqui")


def _md_table(df: pd.DataFrame) -> str:
    df = df.astype(object).where(df.notna(), "-")
    header = "| " + " | ".join(df.columns) + " |"
    divider = "|" + "|".join("---" for _ in df.columns) + "|"
    rows = ["| " + " | ".join(str(v) for v in row) + " |" for row in df.itertuples(index=False)]
    return "\n".join([header, divider, *rows])


def _variation(history: pd.DataFrame, days: int = 30) -> pd.DataFrame:
    """Percent change of the sell price over the last `days` days, per casa."""
    out = []
    for casa, group in history.groupby("casa"):
        group = group.assign(_f=pd.to_datetime(group["fecha"])).sort_values("_f")
        last = group.iloc[-1]
        past = group[group["_f"] <= last["_f"] - pd.Timedelta(days=days)]
        if past.empty:
            continue
        change = (last["venta"] / past.iloc[-1]["venta"] - 1) * 100
        out.append({"casa": casa, f"variacion_{days}d_pct": round(change, 2)})
    return pd.DataFrame(out, columns=["casa", f"variacion_{days}d_pct"])


def _plot_gap(gap: pd.DataFrame, path: Path) -> bool:
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return False

    gap = gap.assign(fecha=pd.to_datetime(gap["fecha"]))
    recent = gap[gap["fecha"] >= gap["fecha"].max() - pd.Timedelta(days=365)]
    fig, ax = plt.subplots(figsize=(9, 4))
    for casa, group in recent[recent["casa"].isin(CHART_CASAS)].groupby("casa"):
        ax.plot(group["fecha"], group["brecha_pct"], label=casa)
    ax.set_title("Gap vs official exchange rate (last 12 months)")
    ax.set_ylabel("%")
    ax.grid(alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)
    return True


def generate(db_path: Path | str | None = None, out_dir: Path | str | None = None) -> Path:
    db = Path(db_path) if db_path else config.DB_PATH
    out = Path(out_dir) if out_dir else config.REPORTS_DIR
    out.mkdir(parents=True, exist_ok=True)

    with sqlite3.connect(db) as conn:
        latest = pd.read_sql("SELECT * FROM v_ultima_cotizacion ORDER BY casa", conn)
        gap = pd.read_sql("SELECT fecha, casa, venta, brecha_pct FROM v_brecha", conn)
        history = pd.read_sql("SELECT casa, fecha, venta FROM cotizaciones", conn)
        runs = pd.read_sql(
            "SELECT run_at, status, rows_loaded, warnings FROM pipeline_runs "
            "ORDER BY run_id DESC LIMIT 5",
            conn,
        )
    if latest.empty:
        raise SystemExit("The database is empty: run `dolar-etl run` first.")

    lines = [
        "# Exchange-rate report",
        "",
        f"_Latest data point: {latest['fecha'].max()} - "
        f"generated {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC_",
        "",
        "## Latest quotes",
        "",
        _md_table(latest),
        "",
        "## 30-day change in sell price",
        "",
        _md_table(_variation(history)),
        "",
    ]

    if not gap.empty:
        last_gap = (
            gap.sort_values("fecha").groupby("casa").tail(1)[["casa", "fecha", "brecha_pct"]]
        )
        lines += ["## Gap vs official rate (latest)", "", _md_table(last_gap), ""]
        if _plot_gap(gap, out / "gap.png"):
            lines += ["![Gap vs official rate](gap.png)", ""]

    lines += ["## Recent pipeline runs", "", _md_table(runs), ""]

    path = out / "summary.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path
