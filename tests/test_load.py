from sample import make_records

from dolar_etl import load, transform


def _setup(tmp_path):
    conn = load.connect(tmp_path / "t.db")
    load.init_db(conn)
    return conn


def test_upsert_is_idempotent(tmp_path):
    conn = _setup(tmp_path)
    df = transform.clean(make_records())
    load.upsert(conn, df)
    load.upsert(conn, df)
    assert conn.execute("SELECT COUNT(*) FROM cotizaciones").fetchone()[0] == 6


def test_upsert_updates_changed_values(tmp_path):
    conn = _setup(tmp_path)
    records = make_records()
    load.upsert(conn, transform.clean(records))
    records[0]["venta"] = 2000  # the source corrected a past value
    load.upsert(conn, transform.clean(records))
    venta = conn.execute(
        "SELECT venta FROM cotizaciones WHERE casa='oficial' ORDER BY fecha LIMIT 1"
    ).fetchone()[0]
    assert venta == 2000


def test_views_compute_gap_and_returns(tmp_path):
    conn = _setup(tmp_path)
    load.upsert(conn, transform.clean(make_records()))

    gap = conn.execute(
        "SELECT brecha_pct FROM v_brecha WHERE casa='blue' ORDER BY fecha"
    ).fetchall()
    assert [round(g[0], 1) for g in gap] == [40.6, 40.9, 41.2]

    returns = conn.execute(
        "SELECT retorno_diario_pct FROM v_retornos WHERE casa='oficial' ORDER BY fecha"
    ).fetchall()
    assert returns[0][0] is None  # no previous day
    assert abs(returns[1][0] - (1015 / 1010 - 1) * 100) < 1e-3  # view rounds to 4 decimals

    latest = conn.execute("SELECT casa, venta FROM v_ultima_cotizacion ORDER BY casa").fetchall()
    assert latest == [("blue", 1440.0), ("oficial", 1020.0)]


def test_last_dates(tmp_path):
    conn = _setup(tmp_path)
    load.upsert(conn, transform.clean(make_records()))
    dates = load.last_dates(conn)
    assert set(dates) == {"oficial", "blue"}


def test_log_run(tmp_path):
    conn = _setup(tmp_path)
    load.log_run(conn, status="success", rows_loaded=6)
    assert conn.execute("SELECT status, rows_loaded FROM pipeline_runs").fetchall() == [
        ("success", 6)
    ]

