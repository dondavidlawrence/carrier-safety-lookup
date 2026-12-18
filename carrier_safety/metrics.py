"""Turn raw FMCSA rows into the numbers a safety manager looks at."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

from .datasets import DRIVER_LEVELS, OPERATION, REVIEW_TYPE, SAFETY_RATING, STATUS, VEHICLE_LEVELS


def parse_date(value) -> date | None:
    """Read the date formats used across these datasets: 20261216, 20261216 2149,
    2026-12-16, 2026-12-16T00:00:00.000, 12/16/2026. Returns None for blanks and "0"."""
    if value is None:
        return None
    s = str(value).strip()
    if not s or s == "0":
        return None
    m = re.match(r"^(\d{4})-?(\d{2})-?(\d{2})", s)
    if m:
        y, mo, d = map(int, m.groups())
    else:
        m = re.match(r"^(\d{1,2})/(\d{1,2})/(\d{4})", s)
        if not m:
            return None
        mo, d, y = map(int, m.groups())
    try:
        return date(y, mo, d)
    except ValueError:
        return None


def to_int(value, default: int = 0) -> int:
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return default


def months_before(d: date, months: int) -> date:
    y, m = divmod(d.year * 12 + (d.month - 1) - months, 12)
    m += 1
    for day in (d.day, 30, 29, 28):
        try:
            return date(y, m, day)
        except ValueError:
            continue
    raise ValueError(d)


def in_window(d: date | None, start: date, end: date) -> bool:
    """SAFER-style window: after the start date, up to and including the end date."""
    return d is not None and start < d <= end


@dataclass
class Carrier:
    dot_number: int
    legal_name: str
    dba_name: str = ""
    status: str = ""
    operation: str = ""
    city: str = ""
    state: str = ""
    power_units: int = 0
    drivers: int = 0
    hazmat: bool = False
    safety_rating: str = ""          # S, C, U or "" (not rated)
    safety_rating_date: date | None = None
    review_type: str = ""
    review_date: date | None = None
    mcs150_date: date | None = None
    added: date | None = None
    docket: str = ""
    raw: dict = field(default_factory=dict, repr=False)

    @property
    def status_text(self) -> str:
        return STATUS.get(self.status, self.status or "Unknown")

    @property
    def operation_text(self) -> str:
        return OPERATION.get(self.operation, self.operation or "Unknown")

    @property
    def rating_text(self) -> str:
        return SAFETY_RATING.get(self.safety_rating, "Not rated")

    @property
    def review_text(self) -> str:
        return REVIEW_TYPE.get(self.review_type, self.review_type)

    @classmethod
    def from_census(cls, row: dict) -> "Carrier":
        prefix, number = row.get("docket1prefix", ""), row.get("docket1", "")
        return cls(
            dot_number=to_int(row.get("dot_number")),
            legal_name=(row.get("legal_name") or "").strip(),
            dba_name=(row.get("dba_name") or "").strip(),
            status=(row.get("status_code") or "").strip().upper(),
            operation=(row.get("carrier_operation") or "").strip().upper(),
            city=(row.get("phy_city") or "").strip(),
            state=(row.get("phy_state") or "").strip(),
            power_units=to_int(row.get("power_units")),
            drivers=to_int(row.get("total_drivers")),
            hazmat=(row.get("hm_ind") or "").strip().upper() == "Y",
            safety_rating=(row.get("safety_rating") or "").strip().upper(),
            safety_rating_date=parse_date(row.get("safety_rating_date")),
            review_type=(row.get("review_type") or "").strip().upper(),
            review_date=parse_date(row.get("review_date")),
            mcs150_date=parse_date(row.get("mcs150_date")),
            added=parse_date(row.get("add_date")),
            docket=f"{prefix}-{number}" if prefix and number and number != "0" else "",
            raw=row,
        )


@dataclass
class OOSStat:
    inspections: int = 0
    out_of_service: int = 0

    @property
    def rate(self) -> float | None:
        if not self.inspections:
            return None
        return 100.0 * self.out_of_service / self.inspections


@dataclass
class InspectionSummary:
    total: int = 0
    vehicle: OOSStat = field(default_factory=OOSStat)
    driver: OOSStat = field(default_factory=OOSStat)
    hazmat: OOSStat = field(default_factory=OOSStat)
    clean: int = 0                    # inspections with zero violations
    violations: int = 0
    by_month: dict = field(default_factory=dict)   # "2026-05" -> [inspections, oos inspections]
    last_inspection: date | None = None


def summarize_inspections(rows: list, start: date, end: date) -> InspectionSummary:
    s = InspectionSummary()
    for row in rows:
        d = parse_date(row.get("insp_date"))
        if not in_window(d, start, end):
            continue
        level = str(row.get("insp_level_id") or "").strip()
        veh_oos = to_int(row.get("vehicle_oos_total")) > 0
        drv_oos = to_int(row.get("driver_oos_total")) > 0
        hm_oos = to_int(row.get("hazmat_oos_total")) > 0
        viol = to_int(row.get("viol_total"))
        any_oos = to_int(row.get("oos_total")) > 0 or veh_oos or drv_oos or hm_oos

        s.total += 1
        s.violations += viol
        s.clean += viol == 0
        if level in VEHICLE_LEVELS:
            s.vehicle.inspections += 1
            s.vehicle.out_of_service += veh_oos
        if level in DRIVER_LEVELS:
            s.driver.inspections += 1
            s.driver.out_of_service += drv_oos
        if (row.get("hazmat_placard_req") or "").strip().upper() == "Y":
            s.hazmat.inspections += 1
            s.hazmat.out_of_service += hm_oos
        key = f"{d.year:04d}-{d.month:02d}"
        bucket = s.by_month.setdefault(key, [0, 0])
        bucket[0] += 1
        bucket[1] += any_oos
        if s.last_inspection is None or d > s.last_inspection:
            s.last_inspection = d
    s.by_month = dict(sorted(s.by_month.items()))
    return s


@dataclass
class CrashSummary:
    fatal: int = 0       # crashes with at least one fatality
    injury: int = 0      # crashes with injuries and no fatality
    tow: int = 0         # tow-away crashes with no injury or fatality
    fatalities: int = 0
    injuries: int = 0
    last_crash: date | None = None

    @property
    def total(self) -> int:
        return self.fatal + self.injury + self.tow

    def per_100_power_units(self, power_units: int) -> float | None:
        if power_units <= 0:
            return None
        return 100.0 * self.total / power_units


def summarize_crashes(rows: list, start: date, end: date) -> CrashSummary:
    c = CrashSummary()
    for row in rows:
        d = parse_date(row.get("report_date"))
        if not in_window(d, start, end):
            continue
        fat, inj = to_int(row.get("fatalities")), to_int(row.get("injuries"))
        c.fatalities += fat
        c.injuries += inj
        if fat > 0:
            c.fatal += 1
        elif inj > 0:
            c.injury += 1
        else:
            c.tow += 1
        if c.last_crash is None or d > c.last_crash:
            c.last_crash = d
    return c


@dataclass
class OOSOrder:
    date: date | None
    reason: str
    status: str
    rescinded: date | None

    @property
    def active(self) -> bool:
        return self.status.upper() == "ACTIVE" and self.rescinded is None


def parse_oos_orders(rows: list) -> list:
    orders = [
        OOSOrder(
            date=parse_date(r.get("oos_date")),
            reason=(r.get("oos_reason") or "").strip(),
            status=(r.get("status") or "").strip().upper(),
            rescinded=parse_date(r.get("rescind_date")),
        )
        for r in rows
    ]
    return sorted(orders, key=lambda o: o.date or date.min, reverse=True)
