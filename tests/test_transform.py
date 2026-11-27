import pandas as pd
from sample import make_records, rec

from dolar_etl import transform


def test_clean_types_dedup_and_sorting():
    records = make_records() + [rec("OFICIAL ", make_records()[0]["fecha"], "1001", "1011")]
    df = transform.clean(records)

    assert df["casa"].tolist().count("oficial") == 3  # duplicate collapsed, name normalised
    assert pd.api.types.is_float_dtype(df["venta"])
    assert df.equals(df.sort_values(["casa", "fecha"]).reset_index(drop=True))
    # the later duplicate wins
    first_oficial = df[df["casa"] == "oficial"].iloc[0]
    assert first_oficial["venta"] == 1011


def test_clean_drops_unusable_rows():
    records = [
        rec("oficial", "2026-01-01", 100, 110),
        rec("oficial", "not-a-date", 100, 110),
        rec("oficial", "2026-01-02", 100, None),
        rec("oficial", "2026-01-03", 100, -5),
    ]
    df = transform.clean(records)
    assert df["fecha"].tolist() == ["2026-01-01"]


def test_zero_buy_price_becomes_missing_not_infinite_spread():
    df = transform.clean([rec("cripto", "2026-01-01", 0, 1200)])
    assert pd.isna(df.loc[0, "compra"])
    assert pd.isna(df.loc[0, "spread_pct"])


def test_spread_calculation():
    df = transform.clean([rec("oficial", "2026-01-01", 1000, 1050)])
    assert df.loc[0, "spread"] == 50
    assert df.loc[0, "spread_pct"] == 5.0


def test_missing_columns_raise():
    try:
        transform.clean([{"casa": "oficial", "fecha": "2026-01-01"}])
    except ValueError as exc:
        assert "venta" in str(exc)
    else:
        raise AssertionError("expected ValueError")


def test_incremental_filter_uses_lookback_per_casa():
    df = transform.clean(
        [rec("oficial", f"2026-01-{d:02d}", 100, 110) for d in range(1, 21)]
        + [rec("blue", f"2026-01-{d:02d}", 150, 160) for d in range(1, 21)]
    )
    filtered = transform.incremental_filter(df, {"oficial": "2026-01-15"}, lookback_days=2)

    oficial = filtered[filtered["casa"] == "oficial"]
    blue = filtered[filtered["casa"] == "blue"]
    assert oficial["fecha"].min() == "2026-01-13"  # 15 - 2 days
    assert len(blue) == 20  # never loaded -> full history
