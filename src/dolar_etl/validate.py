"""Data-quality checks. Hard failures stop the load; soft findings are logged as warnings."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

import pandas as pd

from . import config


class DataQualityError(RuntimeError):
    """Raised when the data violates a rule that makes loading it unsafe."""


@dataclass
class ValidationReport:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors

    def raise_if_failed(self) -> None:
        if self.errors:
            raise DataQualityError("; ".join(self.errors))


def validate(df: pd.DataFrame, today: date | None = None) -> ValidationReport:
    today = today or date.today()
    report = ValidationReport()

    if df.empty:
        report.errors.append("no rows left after cleaning")
        return report

    dates = pd.to_datetime(df["fecha"])
    now = pd.Timestamp(today)

    # --- hard rules: loading this data would corrupt the warehouse -------------------
    duplicates = int(df.duplicated(["casa", "fecha"]).sum())
    if duplicates:
        report.errors.append(f"{duplicates} duplicated (casa, fecha) keys")

    future = int((dates > now).sum())
    if future:
        report.errors.append(f"{future} rows dated in the future")

    if (df["venta"] <= 0).any():
        report.errors.append("non-positive sell prices found")

    # --- soft rules: suspicious, but real markets do surprising things ----------------
    inverted = int((df["compra"] > df["venta"]).sum())
    if inverted:
        report.warnings.append(f"{inverted} rows where buy price > sell price")

    frame = df.assign(_fecha=dates).sort_values(["casa", "_fecha"])

    for casa, last in frame.groupby("casa")["_fecha"].max().items():
        age = (now - last).days
        if age > config.MAX_STALENESS_DAYS:
            report.warnings.append(f"'{casa}' is stale: latest data is {age} days old")

    previous = frame.groupby("casa")["venta"].shift(1)
    change_pct = ((frame["venta"] / previous - 1) * 100).abs()
    outliers = int((change_pct > config.OUTLIER_DAILY_CHANGE_PCT).sum())
    if outliers:
        report.warnings.append(
            f"{outliers} day-over-day moves above {config.OUTLIER_DAILY_CHANGE_PCT:.0f}% "
            "(may be real devaluations - review)"
        )

    return report
