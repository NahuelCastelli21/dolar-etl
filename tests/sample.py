"""Shared test helpers: sample data and a fake HTTP session (no network needed)."""

from __future__ import annotations

from datetime import date, timedelta

import requests


def rec(casa, fecha, compra, venta):
    return {"casa": casa, "fecha": fecha, "compra": compra, "venta": venta}


def make_records(today: date | None = None) -> list[dict]:
    """Three consecutive days for two series, ending today."""
    today = today or date.today()
    days = [(today - timedelta(days=i)).isoformat() for i in (2, 1, 0)]
    oficial = [(1000, 1010), (1005, 1015), (1010, 1020)]
    blue = [(1400, 1420), (1410, 1430), (1420, 1440)]
    return [rec("oficial", d, *p) for d, p in zip(days, oficial, strict=True)] + [
        rec("blue", d, *p) for d, p in zip(days, blue, strict=True)
    ]


class FakeResponse:
    def __init__(self, payload, status=200):
        self._payload = payload
        self.status_code = status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}")

    def json(self):
        return self._payload


class FakeSession:
    """Serves payloads per casa; a value that is an Exception gets raised instead."""

    def __init__(self, payloads: dict):
        self.payloads = payloads
        self.calls: list[str] = []

    def get(self, url, timeout=None):
        casa = url.rsplit("/", 1)[-1]
        self.calls.append(casa)
        value = self.payloads[casa]
        if isinstance(value, Exception):
            raise value
        return FakeResponse(value)


def payloads_from(records: list[dict]) -> dict:
    out: dict = {}
    for r in records:
        out.setdefault(r["casa"], []).append(r)
    return out

