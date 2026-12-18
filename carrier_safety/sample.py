"""Offline demo source: answers queries from the fictional sample_data.json."""
from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

PATH = Path(__file__).with_name("sample_data.json")
SAMPLE_DOTS = (9900001, 9900002)


def load() -> dict:
    return json.loads(PATH.read_text())


def as_of() -> date:
    return date.fromisoformat(load()["as_of"])


class SampleSource:
    """A stand-in for SocrataClient that filters the sample rows by USDOT number or name."""

    def __init__(self, data: dict | None = None):
        self.data = data or load()
        self.calls: list = []

    def __call__(self, dataset: str, params: dict) -> list:
        self.calls.append((dataset, dict(params)))
        if params.get("$offset", 0):
            return []
        rows = self.data.get(dataset, [])
        text = " ".join(str(v) for v in params.values())
        like = re.search(r"like '%(.+?)%'", text)
        if like:
            term = like.group(1)
            return [r for r in rows if term in r.get("legal_name", "").upper() or term in r.get("dba_name", "").upper()]
        m = re.search(r"dot_number\D*?(\d+)", " ".join(f"{k}={v}" for k, v in params.items()))
        if not m:
            return list(rows)
        dot = int(m.group(1))
        return [r for r in rows if int(r.get("dot_number", 0)) == dot]
