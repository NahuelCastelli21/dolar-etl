import json
import re

from sample import FakeSession, make_records, payloads_from

from dolar_etl import dashboard, pipeline


def _payload(path):
    html = path.read_text(encoding="utf-8")
    raw = re.search(r'<script id="data" type="application/json">(.*?)</script>', html, re.S)
    return html, json.loads(raw.group(1))


def _build(tmp_path, records, **kwargs):
    payloads = payloads_from(records)
    pipeline.run(
        casas=list(payloads),
        db_path=tmp_path / "t.db",
        raw_dir=tmp_path / "raw",
        session=FakeSession(payloads),
    )
    return dashboard.generate(db_path=tmp_path / "t.db", out_dir=tmp_path / "out", **kwargs)


def test_dashboard_embeds_data_and_has_no_external_requests(tmp_path):
    path = _build(tmp_path, make_records(), author="Ana", repo_url="https://github.com/ana/x")
    html, data = _payload(path)

    assert data["hero"]["key"] == "blue"
    assert data["author"] == "Ana"
    assert [t["key"] for t in data["tiles"]] == ["oficial", "blue"]
    assert data["pipeline"]["status"] == "success"
    # gap = (1440 / 1020 - 1) * 100 on the last day
    assert data["hero"]["value"] == 41.2
    assert "__DATA__" not in html
    # self-contained: nothing is fetched from a CDN
    assert not re.search(r'(src|href)="https?://', html)
    assert "fetch(" not in html


def test_dashboard_works_without_parallel_rates(tmp_path):
    only_official = [r for r in make_records() if r["casa"] == "oficial"]
    path = _build(tmp_path, only_official)
    _, data = _payload(path)
    assert data["hero"] is None
    assert data["gap"]["series"] == []
    assert len(data["tiles"]) == 1


def test_script_closing_tag_in_data_cannot_break_the_page(tmp_path):
    path = _build(tmp_path, make_records(), author="</script><b>x")
    html, data = _payload(path)  # still parses: "</" was escaped
    assert data["author"] == "</script><b>x"
    assert html.count("</script>") == 2  # the data block and the code block only
