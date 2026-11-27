from datetime import date

from sample import make_records, rec

from dolar_etl import transform, validate

TODAY = date(2026, 1, 10)


def _df(records):
    return transform.clean(records)


def test_valid_data_passes_without_warnings():
    report = validate.validate(_df(make_records(TODAY)), today=TODAY)
    assert report.ok
    assert report.warnings == []


def test_future_dates_are_a_hard_error():
    df = _df([rec("oficial", "2026-02-01", 100, 110)])
    report = validate.validate(df, today=TODAY)
    assert not report.ok
    try:
        report.raise_if_failed()
    except validate.DataQualityError as exc:
        assert "future" in str(exc)
    else:
        raise AssertionError("expected DataQualityError")


def test_empty_dataframe_is_an_error():
    report = validate.validate(_df([rec("oficial", "bad", 1, 1)]), today=TODAY)
    assert not report.ok


def test_big_jump_is_only_a_warning():
    df = _df([rec("oficial", "2026-01-08", 100, 100), rec("oficial", "2026-01-09", 200, 220)])
    report = validate.validate(df, today=TODAY)
    assert report.ok
    assert any("day-over-day" in w for w in report.warnings)


def test_stale_series_is_flagged():
    df = _df([rec("blue", "2025-12-01", 100, 110)])
    report = validate.validate(df, today=TODAY)
    assert any("stale" in w for w in report.warnings)


def test_inverted_prices_warn():
    df = _df([rec("blue", "2026-01-09", 120, 110)])
    report = validate.validate(df, today=TODAY)
    assert any("buy price" in w for w in report.warnings)
