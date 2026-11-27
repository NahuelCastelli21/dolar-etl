import requests
from sample import FakeSession, make_records, payloads_from

from dolar_etl import extract


def test_extract_all_collects_records_and_saves_raw(tmp_path):
    payloads = payloads_from(make_records())
    records, failed = extract.extract_all(
        ["oficial", "blue"], session=FakeSession(payloads), raw_dir=tmp_path
    )
    assert len(records) == 6
    assert failed == []
    assert len(list(tmp_path.glob("*.json"))) == 2


def test_one_failing_series_does_not_abort_the_run(tmp_path):
    payloads = payloads_from(make_records())
    payloads["blue"] = requests.ConnectionError("boom")
    records, failed = extract.extract_all(
        ["oficial", "blue"], session=FakeSession(payloads), raw_dir=tmp_path
    )
    assert failed == ["blue"]
    assert {r["casa"] for r in records} == {"oficial"}


def test_all_series_failing_raises(tmp_path):
    session = FakeSession({"oficial": requests.Timeout("slow")})
    try:
        extract.extract_all(["oficial"], session=session, raw_dir=tmp_path)
    except extract.ExtractionError:
        pass
    else:
        raise AssertionError("expected ExtractionError")


def test_unexpected_payload_is_rejected(tmp_path):
    session = FakeSession({"oficial": {"error": "nope"}})
    try:
        extract.extract_all(["oficial"], session=session, raw_dir=tmp_path)
    except extract.ExtractionError:
        pass
    else:
        raise AssertionError("expected ExtractionError")
