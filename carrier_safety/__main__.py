"""Command line: python -m carrier_safety <USDOT> [options]"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import date

from . import datasets as ds
from .client import DataError, SocrataClient
from .flags import Settings
from .lookup import NotFound, build_report, clean_dot, search_by_name
from .report import CSV_FIELDS, to_csv_row, to_dict, to_markdown, to_text


def make_source(args):
    if args.demo:
        from .sample import SampleSource, as_of
        args.as_of = args.as_of or as_of()
        return SampleSource()
    return SocrataClient(timeout=args.timeout)


def settings_from(args) -> Settings:
    return Settings(
        national_avg={"vehicle": args.vehicle_avg, "driver": args.driver_avg, "hazmat": args.hazmat_avg},
        min_inspections=args.min_inspections,
    )


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="python -m carrier_safety",
                                description="Flag motor carrier safety risk from FMCSA's public data.")
    p.add_argument("dot", nargs="*", help="one or more USDOT numbers")
    p.add_argument("--search", metavar="NAME", help="find USDOT numbers by carrier name")
    p.add_argument("--batch", metavar="FILE", help="text or CSV file with one USDOT number per line (first column)")
    p.add_argument("--csv", metavar="OUT", help="write a one-row-per-carrier CSV summary")
    p.add_argument("--json", action="store_true", help="print JSON instead of text")
    p.add_argument("--markdown", action="store_true", help="print Markdown instead of text")
    p.add_argument("--serve", action="store_true", help="start a local web page")
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--demo", action="store_true", help="use the bundled fictional sample data (works offline)")
    p.add_argument("--as-of", type=date.fromisoformat, help="end of the 24-month window, YYYY-MM-DD (default today)")
    p.add_argument("--min-inspections", type=int, default=5, help="minimum inspections before a rate is flagged")
    p.add_argument("--vehicle-avg", type=float, default=ds.NATIONAL_AVG_OOS["vehicle"])
    p.add_argument("--driver-avg", type=float, default=ds.NATIONAL_AVG_OOS["driver"])
    p.add_argument("--hazmat-avg", type=float, default=ds.NATIONAL_AVG_OOS["hazmat"])
    p.add_argument("--timeout", type=float, default=60.0)
    args = p.parse_args(argv)

    source = make_source(args)
    settings = settings_from(args)

    if args.serve:
        from .web import serve
        serve(source, settings, port=args.port, as_of=args.as_of, demo=args.demo)
        return 0

    try:
        if args.search:
            rows = search_by_name(source, args.search)
            if not rows:
                print("No carriers matched.")
            for r in rows:
                print(f"{r.get('dot_number', ''):>8}  {r.get('legal_name', '')[:45]:<45} "
                      f"{r.get('phy_city', '')}, {r.get('phy_state', '')}  status {r.get('status_code', '?')}  "
                      f"{r.get('power_units', '0')} PU")
            return 0

        dots = list(args.dot)
        if args.batch:
            with open(args.batch, newline="") as fh:
                for row in csv.reader(fh):
                    if row and row[0].strip() and any(ch.isdigit() for ch in row[0]):
                        dots.append(row[0])
        if not dots:
            p.print_help()
            return 2

        reports, failures = [], 0
        for dot in dots:
            try:
                reports.append(build_report(source, clean_dot(dot), as_of=args.as_of, settings=settings))
            except (NotFound, ValueError) as err:
                failures += 1
                print(f"{dot}: {err}", file=sys.stderr)

        if args.csv:
            with open(args.csv, "w", newline="") as fh:
                w = csv.DictWriter(fh, fieldnames=CSV_FIELDS)
                w.writeheader()
                for r in reports:
                    w.writerow(to_csv_row(r))
            print(f"Wrote {len(reports)} carrier(s) to {args.csv}")
        elif args.json:
            out = [to_dict(r) for r in reports]
            print(json.dumps(out[0] if len(out) == 1 else out, indent=2))
        else:
            render = to_markdown if args.markdown else to_text
            print(("\n\n" + "-" * 72 + "\n\n").join(render(r) for r in reports))
        return 1 if failures and not reports else 0
    except DataError as err:
        print(f"Data portal error: {err}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
