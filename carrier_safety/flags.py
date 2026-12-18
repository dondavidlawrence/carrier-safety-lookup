"""Plain, explainable risk rules. Each flag says what was found and why it matters.

These rules are this tool's own screening logic. They are NOT FMCSA's Safety
Measurement System (SMS) percentiles and NOT a DOT safety rating.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from .metrics import Carrier, CrashSummary, InspectionSummary, months_before

HIGH, MEDIUM, INFO = "high", "medium", "info"
ORDER = {HIGH: 0, MEDIUM: 1, INFO: 2}


@dataclass
class Settings:
    national_avg: dict = field(default_factory=dict)  # {"vehicle": 22.26, ...}
    min_inspections: int = 5        # fewer than this and a rate is too noisy to flag
    high_multiple: float = 2.0      # rate at or above this multiple of the average is high
    stale_mcs150_months: int = 24   # MCS-150 must be updated every 24 months (49 CFR 390.19)
    new_entrant_months: int = 18    # New Entrant Safety Assurance period


@dataclass
class Flag:
    level: str
    code: str
    message: str


def _rate_flag(kind: str, stat, settings: Settings) -> Flag | None:
    avg = settings.national_avg.get(kind)
    rate = stat.rate
    if avg is None or rate is None:
        return None
    label = kind.capitalize()
    detail = f"{rate:.1f}% ({stat.out_of_service} of {stat.inspections}) vs. {avg:.2f}% national average"
    if stat.inspections < settings.min_inspections:
        if rate > avg:
            return Flag(INFO, f"{kind}_oos_small_sample",
                        f"{label} out-of-service rate {detail}, but only {stat.inspections} inspections, too few to read much into.")
        return None
    if rate >= settings.high_multiple * avg:
        return Flag(HIGH, f"{kind}_oos_high", f"{label} out-of-service rate {detail}: at least {settings.high_multiple:g}x the average.")
    if rate > avg:
        return Flag(MEDIUM, f"{kind}_oos_above_avg", f"{label} out-of-service rate {detail}: above the average.")
    return None


def evaluate(carrier: Carrier, insp: InspectionSummary, crashes: CrashSummary, oos_orders: list,
             as_of: date, settings: Settings) -> list:
    flags: list = []

    # Operating status and orders
    if carrier.status and carrier.status != "A":
        flags.append(Flag(HIGH, "not_active", f"USDOT status is {carrier.status_text}, not Active."))
    active_orders = [o for o in oos_orders if o.active]
    for o in active_orders:
        when = o.date.isoformat() if o.date else "date unknown"
        flags.append(Flag(HIGH, "oos_order_active", f"Active out-of-service order ({o.reason or 'reason not listed'}, {when})."))
    for o in oos_orders:
        if not o.active:
            when = o.date.isoformat() if o.date else "date unknown"
            flags.append(Flag(INFO, "oos_order_past", f"Past out-of-service order, no longer active ({o.reason or 'reason not listed'}, {when})."))

    # Safety rating
    if carrier.safety_rating == "U":
        flags.append(Flag(HIGH, "rating_unsatisfactory", "Safety rating is Unsatisfactory."))
    elif carrier.safety_rating == "C":
        flags.append(Flag(MEDIUM, "rating_conditional", "Safety rating is Conditional."))
    elif not carrier.safety_rating:
        flags.append(Flag(INFO, "not_rated", "Not rated. Most carriers have never had a compliance review, so this alone isn't a warning."))

    # Out-of-service rates
    for kind in ("vehicle", "driver", "hazmat"):
        f = _rate_flag(kind, getattr(insp, kind), settings)
        if f:
            flags.append(f)

    # Registration upkeep
    if carrier.mcs150_date and carrier.mcs150_date < months_before(as_of, settings.stale_mcs150_months):
        flags.append(Flag(MEDIUM, "mcs150_stale",
                          f"MCS-150 last updated {carrier.mcs150_date.isoformat()}, more than {settings.stale_mcs150_months} months ago. "
                          "Carriers must update it every 24 months or risk deactivation."))
    if carrier.added and carrier.added > months_before(as_of, settings.new_entrant_months):
        flags.append(Flag(INFO, "new_entrant", f"USDOT number added {carrier.added.isoformat()}: a new carrier with a short track record."))

    # Data sufficiency and crashes
    if insp.total == 0 and carrier.power_units > 0:
        flags.append(Flag(INFO, "no_inspections", "No roadside inspections in the window, so out-of-service rates can't be judged."))
    if crashes.fatal:
        flags.append(Flag(INFO, "fatal_crash",
                          f"{crashes.fatal} crash(es) with a fatality in the window. Crash records don't show who was at fault."))

    return sorted(flags, key=lambda f: ORDER[f.level])


def overall(flags: list, insp: InspectionSummary) -> str:
    levels = {f.level for f in flags}
    if HIGH in levels:
        return "High"
    if MEDIUM in levels:
        return "Elevated"
    if insp.total == 0:
        return "Not enough data"
    return "Low"
