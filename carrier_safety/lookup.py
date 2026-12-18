"""Build the FMCSA queries for one carrier and assemble a report."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

from . import datasets as ds
from .client import Fetch, dedupe, get_all
from .flags import Settings, evaluate, overall
from .metrics import (Carrier, CrashSummary, InspectionSummary, months_before, parse_oos_orders,
                      summarize_crashes, summarize_inspections, to_int)

WINDOW_MONTHS = 24

INSPECTION_FIELDS = ("inspection_id,insp_date,insp_level_id,report_state,viol_total,oos_total,"
                     "driver_oos_total,vehicle_oos_total,hazmat_oos_total,hazmat_placard_req,post_acc_ind")
CRASH_FIELDS = "crash_id,report_date,report_state,fatalities,injuries,tow_away"


class NotFound(LookupError):
    pass


@dataclass
class Report:
    carrier: Carrier
    as_of: date
    start: date
    inspections: InspectionSummary
    crashes: CrashSummary
    oos_orders: list
    flags: list
    risk: str
    settings: Settings
    sources: dict = field(default_factory=dict)


def clean_dot(value) -> int:
    digits = re.sub(r"\D", "", str(value))
    if not digits or len(digits) > 8 or int(digits) == 0:
        raise ValueError(f"Not a USDOT number: {value!r}")
    return int(digits)


def fetch_census(fetch: Fetch, dot: int) -> dict:
    rows = fetch(ds.CENSUS, {"dot_number": str(dot)})
    if not rows:
        raise NotFound(f"USDOT {dot} is not in FMCSA's Company Census File.")
    return rows[0]


def fetch_inspections(fetch: Fetch, dot: int, start: date, end: date) -> list:
    params = {
        "$select": INSPECTION_FIELDS,
        "$where": f"dot_number={dot} AND insp_date>'{start:%Y%m%d}' AND insp_date<='{end:%Y%m%d}'",
        "$order": "inspection_id",
    }
    return dedupe(get_all(fetch, ds.INSPECTIONS, params), "inspection_id")


def fetch_crashes(fetch: Fetch, dot: int, start: date, end: date) -> list:
    params = {
        "$select": CRASH_FIELDS,
        "$where": f"dot_number='{dot}' AND report_date>'{start:%Y%m%d}' AND report_date<='{end:%Y%m%d}'",
        "$order": "crash_id",
    }
    return dedupe(get_all(fetch, ds.CRASHES, params), "crash_id")


def fetch_oos_orders(fetch: Fetch, dot: int) -> list:
    return fetch(ds.OOS_ORDERS, {"$where": f"dot_number='{dot}' OR dot_number='{dot:08d}'", "$limit": 100})


def build_report(fetch: Fetch, dot, as_of: date | None = None, settings: Settings | None = None) -> Report:
    dot = clean_dot(dot)
    as_of = as_of or date.today()
    start = months_before(as_of, WINDOW_MONTHS)
    settings = settings or Settings(national_avg=dict(ds.NATIONAL_AVG_OOS))

    carrier = Carrier.from_census(fetch_census(fetch, dot))
    insp = summarize_inspections(fetch_inspections(fetch, dot, start, as_of), start, as_of)
    crashes = summarize_crashes(fetch_crashes(fetch, dot, start, as_of), start, as_of)
    orders = parse_oos_orders(fetch_oos_orders(fetch, dot))
    flags = evaluate(carrier, insp, crashes, orders, as_of, settings)
    return Report(carrier, as_of, start, insp, crashes, orders, flags, overall(flags, insp), settings,
                  sources={k: ds.BASE_URL.format(dataset=k) for k in (ds.CENSUS, ds.INSPECTIONS, ds.CRASHES, ds.OOS_ORDERS)})


def search_by_name(fetch: Fetch, name: str, limit: int = 15) -> list:
    """Find carriers whose legal or DBA name contains the words given."""
    term = re.sub(r"[^A-Z0-9 &.\-]", " ", name.upper())
    term = re.sub(r"\s+", " ", term).strip()
    if len(term) < 3:
        raise ValueError("Give at least 3 letters of the carrier's name.")
    params = {
        "$select": "dot_number,legal_name,dba_name,phy_city,phy_state,status_code,power_units",
        "$where": f"upper(legal_name) like '%{term}%' OR upper(dba_name) like '%{term}%'",
        "$limit": limit,
    }
    rows = fetch(ds.CENSUS, params)
    rows.sort(key=lambda r: (r.get("status_code") != "A", -to_int(r.get("power_units"))))
    return rows
