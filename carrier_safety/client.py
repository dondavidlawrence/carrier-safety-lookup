"""A small read-only client for the Socrata (SODA) API on data.transportation.gov.

Uses only the Python standard library. An app token is optional; without one
the portal applies a shared, lower rate limit. Get a free token at
https://data.transportation.gov/profile/edit/developer_settings and set it as
SOCRATA_APP_TOKEN.
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Callable, Iterable

from . import __version__
from .datasets import BASE_URL

Fetch = Callable[[str, dict], list]

USER_AGENT = f"carrier-safety-lookup/{__version__}"


class DataError(RuntimeError):
    """Raised when the open data portal can't be reached or returns an error."""


class SocrataClient:
    def __init__(self, app_token: str | None = None, timeout: float = 60.0, retries: int = 3):
        self.app_token = app_token if app_token is not None else os.environ.get("SOCRATA_APP_TOKEN")
        self.timeout = timeout
        self.retries = retries

    def url(self, dataset: str, params: dict) -> str:
        return BASE_URL.format(dataset=dataset) + "?" + urllib.parse.urlencode(params)

    def get(self, dataset: str, params: dict) -> list:
        url = self.url(dataset, params)
        headers = {"Accept": "application/json", "User-Agent": USER_AGENT}
        if self.app_token:
            headers["X-App-Token"] = self.app_token
        last_error: Exception | None = None
        for attempt in range(self.retries):
            try:
                req = urllib.request.Request(url, headers=headers)
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    return json.loads(resp.read().decode("utf-8"))
            except urllib.error.HTTPError as err:
                last_error = err
                if err.code in (429, 500, 502, 503, 504) and attempt < self.retries - 1:
                    time.sleep(2 ** attempt)
                    continue
                detail = err.read().decode("utf-8", "replace")[:300]
                raise DataError(f"{dataset}: HTTP {err.code} {detail}") from err
            except (urllib.error.URLError, TimeoutError) as err:
                last_error = err
                if attempt < self.retries - 1:
                    time.sleep(2 ** attempt)
                    continue
        raise DataError(f"{dataset}: could not reach data.transportation.gov ({last_error})")

    __call__ = get


def get_all(fetch: Fetch, dataset: str, params: dict, page_size: int = 50000, max_rows: int = 500000) -> list:
    """Page through a query with $limit/$offset. Requires an $order for stable paging."""
    rows: list = []
    offset = 0
    while offset < max_rows:
        page = fetch(dataset, {**params, "$limit": page_size, "$offset": offset})
        rows.extend(page)
        if len(page) < page_size:
            break
        offset += page_size
    return rows


def dedupe(rows: Iterable[dict], key: str) -> list:
    seen: set = set()
    out = []
    for row in rows:
        k = row.get(key)
        if k is not None and k in seen:
            continue
        seen.add(k)
        out.append(row)
    return out
