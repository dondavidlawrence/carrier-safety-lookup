"""Render a Report as text, Markdown, JSON-ready dict, or a CSV row."""
from __future__ import annotations

from datetime import date

from .datasets import DATASET_NAMES, NATIONAL_AVG_SOURCE
from .lookup import Report

DISCLAIMER = ("Screening aid built on FMCSA public data. It is not FMCSA's SMS score or a DOT safety rating, "
              "and it doesn't show who was at fault in a crash. Confirm on SAFER (safer.fmcsa.dot.gov) before relying on it.")


def _d(value: date | None) -> str:
    return value.isoformat() if value else "n/a"


def _pct(rate: float | None) -> str:
    return "n/a" if rate is None else f"{rate:.1f}%"


def _bar(rate: float | None, avg: float | None, width: int = 24) -> str:
    if rate is None:
        return ""
    scale = max(rate, (avg or 0) * 2, 1.0)
    filled = round(width * rate / scale)
    mark = round(width * avg / scale) if avg else None
    cells = ["#" if i < filled else "." for i in range(width)]
    if mark is not None and 0 <= mark < width:
        cells[mark] = "|"
    return "".join(cells)


def oos_rows(r: Report):
    for kind in ("vehicle", "driver", "hazmat"):
        stat = getattr(r.inspections, kind)
        yield kind, stat, r.settings.national_avg.get(kind)


def to_text(r: Report) -> str:
    c = r.carrier
    lines = [
        f"{c.legal_name}" + (f" (DBA {c.dba_name})" if c.dba_name else ""),
        f"USDOT {c.dot_number}" + (f" | {c.docket}" if c.docket else "") + f" | {c.city}, {c.state}",
        f"Status: {c.status_text} | Operation: {c.operation_text} | Power units: {c.power_units} | Drivers: {c.drivers}"
        + (" | Hazmat" if c.hazmat else ""),
        f"Safety rating: {c.rating_text}" + (f" ({_d(c.safety_rating_date)}, {c.review_text})" if c.safety_rating else "")
        + f" | MCS-150 updated: {_d(c.mcs150_date)}",
        "",
        f"RISK: {r.risk.upper()}",
        "",
        f"Roadside inspections, 24 months to {_d(r.as_of)}: {r.inspections.total} "
        f"({r.inspections.clean} with no violations)",
        f"  {'Type':<8} {'Insp':>6} {'OOS':>5} {'Rate':>7} {'Nat avg':>8}   (# = carrier, | = national avg)",
    ]
    for kind, stat, avg in oos_rows(r):
        avg_s = f"{avg:.2f}%" if avg is not None else "n/a"
        lines.append(f"  {kind.capitalize():<8} {stat.inspections:>6} {stat.out_of_service:>5} {_pct(stat.rate):>7} {avg_s:>8}   {_bar(stat.rate, avg)}")
    cr = r.crashes
    per100 = cr.per_100_power_units(c.power_units)
    lines += [
        "",
        f"Crashes, same window: {cr.total} (fatal {cr.fatal}, injury {cr.injury}, tow-away {cr.tow})"
        + (f" | {per100:.1f} per 100 power units" if per100 is not None else ""),
    ]
    if r.oos_orders:
        lines.append(f"Out-of-service orders on file: {len(r.oos_orders)}")
    lines += ["", "Flags:"]
    if r.flags:
        lines += [f"  [{f.level.upper():<6}] {f.message}" for f in r.flags]
    else:
        lines.append("  None.")
    lines += ["", DISCLAIMER]
    return "\n".join(lines)


def to_markdown(r: Report) -> str:
    c = r.carrier
    out = [
        f"## {c.legal_name}" + (f" (DBA {c.dba_name})" if c.dba_name else ""),
        "",
        f"**Risk: {r.risk}** · USDOT {c.dot_number}" + (f" · {c.docket}" if c.docket else "") + f" · {c.city}, {c.state}",
        "",
        f"- Status: {c.status_text}; operation: {c.operation_text}; {c.power_units} power units, {c.drivers} drivers",
        f"- Safety rating: {c.rating_text}" + (f" ({_d(c.safety_rating_date)})" if c.safety_rating else ""),
        f"- MCS-150 last updated: {_d(c.mcs150_date)}",
        "",
        f"| 24 months to {_d(r.as_of)} | Inspections | Out of service | Rate | National avg |",
        "|---|---:|---:|---:|---:|",
    ]
    for kind, stat, avg in oos_rows(r):
        out.append(f"| {kind.capitalize()} | {stat.inspections} | {stat.out_of_service} | {_pct(stat.rate)} | "
                   + (f"{avg:.2f}%" if avg is not None else "n/a") + " |")
    cr = r.crashes
    out += ["", f"Crashes: {cr.total} (fatal {cr.fatal}, injury {cr.injury}, tow-away {cr.tow})", "", "**Flags**", ""]
    out += [f"- {f.level.upper()}: {f.message}" for f in r.flags] or ["- None"]
    out += ["", f"_{DISCLAIMER}_"]
    return "\n".join(out)


def to_dict(r: Report) -> dict:
    c = r.carrier
    return {
        "dot_number": c.dot_number,
        "legal_name": c.legal_name,
        "dba_name": c.dba_name,
        "location": f"{c.city}, {c.state}",
        "status": c.status_text,
        "operation": c.operation_text,
        "power_units": c.power_units,
        "drivers": c.drivers,
        "hazmat": c.hazmat,
        "safety_rating": c.rating_text,
        "safety_rating_date": _d(c.safety_rating_date) if c.safety_rating_date else None,
        "mcs150_date": _d(c.mcs150_date) if c.mcs150_date else None,
        "window": {"start_exclusive": _d(r.start), "end": _d(r.as_of)},
        "inspections": {
            "total": r.inspections.total,
            "clean": r.inspections.clean,
            "by_month": r.inspections.by_month,
            **{kind: {"inspections": s.inspections, "out_of_service": s.out_of_service,
                      "rate_pct": None if s.rate is None else round(s.rate, 2), "national_avg_pct": avg}
               for kind, s, avg in oos_rows(r)},
        },
        "crashes": {"total": r.crashes.total, "fatal": r.crashes.fatal, "injury": r.crashes.injury,
                    "tow": r.crashes.tow, "per_100_power_units": r.crashes.per_100_power_units(c.power_units)},
        "oos_orders": [{"date": _d(o.date), "reason": o.reason, "status": o.status, "active": o.active} for o in r.oos_orders],
        "risk": r.risk,
        "flags": [{"level": f.level, "code": f.code, "message": f.message} for f in r.flags],
        "national_avg_source": NATIONAL_AVG_SOURCE,
        "sources": {DATASET_NAMES[k]: url for k, url in r.sources.items()},
        "disclaimer": DISCLAIMER,
    }


CSV_FIELDS = ["dot_number", "legal_name", "state", "status", "power_units", "safety_rating", "risk",
              "inspections", "vehicle_oos_pct", "driver_oos_pct", "hazmat_oos_pct", "crashes", "fatal_crashes",
              "mcs150_date", "flags"]


def to_csv_row(r: Report) -> dict:
    c, i = r.carrier, r.inspections

    def rate(s):
        return "" if s.rate is None else f"{s.rate:.1f}"

    return {
        "dot_number": c.dot_number, "legal_name": c.legal_name, "state": c.state, "status": c.status_text,
        "power_units": c.power_units, "safety_rating": c.rating_text, "risk": r.risk, "inspections": i.total,
        "vehicle_oos_pct": rate(i.vehicle), "driver_oos_pct": rate(i.driver), "hazmat_oos_pct": rate(i.hazmat),
        "crashes": r.crashes.total, "fatal_crashes": r.crashes.fatal, "mcs150_date": _d(c.mcs150_date),
        "flags": "; ".join(f.code for f in r.flags if f.level != "info"),
    }
