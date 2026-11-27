"""Transform: enforce types, drop unusable rows, deduplicate and derive spread metrics."""

from __future__ import annotations

from datetime import date, timedelta

import pandas as pd

REQUIRED_COLUMNS = ["casa", "fecha", "compra", "venta"]


def clean(records: list[dict]) -> pd.DataFrame:
    """Turn raw API records into a typed, deduplicated DataFrame (one row per casa+fecha)."""
    df = pd.DataFrame.from_records(records)
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"Raw data is missing required columns: {missing}")

    df = df.loc[:, REQUIRED_COLUMNS].copy()
    df["casa"] = df["casa"].astype(str).str.strip().str.lower()
    df["fecha"] = pd.to_datetime(df["fecha"], errors="coerce")
    df["compra"] = pd.to_numeric(df["compra"], errors="coerce").astype("float64")
    df["venta"] = pd.to_numeric(df["venta"], errors="coerce").astype("float64")

    # A buy price of zero or below is a missing value, not a real quote.
    df["compra"] = df["compra"].where(df["compra"] > 0)

    df = df.dropna(subset=["casa", "fecha", "venta"])
    df = df[df["venta"] > 0]
    df = df.drop_duplicates(subset=["casa", "fecha"], keep="last")

    df["spread"] = (df["venta"] - df["compra"]).round(4)
    df["spread_pct"] = ((df["venta"] / df["compra"] - 1) * 100).round(4)
    df["fecha"] = df["fecha"].dt.strftime("%Y-%m-%d")
    return df.sort_values(["casa", "fecha"]).reset_index(drop=True)


def incremental_filter(
    df: pd.DataFrame, last_dates: dict[str, str], lookback_days: int
) -> pd.DataFrame:
    """Keep only rows newer than (last loaded date - lookback) for each casa.

    Casas never loaded before keep all their history.
    """

    def cutoff(casa: str) -> str:
        last = last_dates.get(casa)
        if last is None:
            return "0000-00-00"
        return (date.fromisoformat(last) - timedelta(days=lookback_days)).isoformat()

    cutoffs = df["casa"].map(cutoff)
    return df[df["fecha"] >= cutoffs].reset_index(drop=True)
