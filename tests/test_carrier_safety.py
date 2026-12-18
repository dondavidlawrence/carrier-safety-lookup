import io
import json
import unittest
from contextlib import redirect_stdout
from datetime import date

from carrier_safety import __main__ as cli
from carrier_safety.client import SocrataClient, dedupe, get_all
from carrier_safety.datasets import CENSUS, CRASHES, INSPECTIONS, NATIONAL_AVG_OOS, OOS_ORDERS
from carrier_safety.flags import Settings, evaluate, overall
from carrier_safety.lookup import NotFound, build_report, clean_dot, search_by_name
from carrier_safety.metrics import (Carrier, CrashSummary, InspectionSummary, OOSStat, months_before,
                                    parse_date, parse_oos_orders, summarize_crashes, summarize_inspections)
from carrier_safety.report import to_csv_row, to_dict, to_markdown, to_text
from carrier_safety.sample import SampleSource, as_of
from carrier_safety.web import report_html

END = date(2026, 11, 8)
START = months_before(END, 24)


def insp(d, level, veh=0, drv=0, hm=0, placard="N", viol=0, iid=None):
    return {"inspection_id": iid or f"{d}{level}{veh}{drv}{hm}", "insp_date": d, "insp_level_id": level,
            "vehicle_oos_total": str(veh), "driver_oos_total": str(drv), "hazmat_oos_total": str(hm),
            "oos_total": str(veh + drv + hm), "hazmat_placard_req": placard, "viol_total": str(viol)}


def settings():
    return Settings(national_avg=dict(NATIONAL_AVG_OOS))


class DatesTest(unittest.TestCase):
    def test_formats(self):
        for s in ("20261216", "20261216 2149", "2026-12-16", "2026-12-16T00:00:00.000", "12/16/2026"):
            self.assertEqual(parse_date(s), date(2026, 12, 16), s)
        for s in (None, "", "0", "junk", "20261340"):
            self.assertIsNone(parse_date(s), s)

    def test_months_before(self):
        self.assertEqual(months_before(date(2026, 11, 8), 24), date(2024, 11, 8))
        self.assertEqual(months_before(date(2026, 3, 31), 1), date(2026, 2, 28))
        self.assertEqual(months_before(date(2028, 2, 29), 12), date(2027, 2, 28))


class InspectionMathTest(unittest.TestCase):
    def test_safer_counting_rules(self):
        rows = [
            insp("20250101", "1", veh=1, drv=1),           # counts as vehicle and driver inspection
            insp("20250102", "2", veh=0, drv=0),           # vehicle + driver
            insp("20250103", "3", drv=1),                  # driver only
            insp("20250104", "5", veh=2),                  # vehicle only, OOS counted once
            insp("20250105", "4"),                         # special study: neither
            insp("20250106", "3", placard="Y", hm=1),      # hazmat inspection with hazmat OOS
            insp("20241108", "1", veh=1),                  # on the start date: excluded
            insp("20261108", "2", drv=1),                  # on the end date: included
            insp("20261109", "2", veh=1),                  # after the end: excluded
        ]
        s = summarize_inspections(rows, START, END)
        self.assertEqual(s.total, 7)
        self.assertEqual((s.vehicle.inspections, s.vehicle.out_of_service), (4, 2))
        self.assertEqual((s.driver.inspections, s.driver.out_of_service), (5, 3))
        self.assertEqual((s.hazmat.inspections, s.hazmat.out_of_service), (1, 1))
        self.assertAlmostEqual(s.vehicle.rate, 50.0)
        self.assertEqual(s.last_inspection, date(2026, 11, 8))
        self.assertEqual(s.by_month["2025-01"], [6, 4])

    def test_empty_rate_is_none(self):
        self.assertIsNone(OOSStat().rate)

    def test_crash_classes(self):
        rows = [
            {"report_date": "20250301", "fatalities": "1", "injuries": "2"},
            {"report_date": "20250302", "fatalities": "0", "injuries": "1"},
            {"report_date": "20250303", "fatalities": "0", "injuries": "0", "tow_away": "Y"},
            {"report_date": "20230303", "fatalities": "1", "injuries": "0"},   # outside window
        ]
        c = summarize_crashes(rows, START, END)
        self.assertEqual((c.fatal, c.injury, c.tow, c.total), (1, 1, 1, 3))
        self.assertEqual((c.fatalities, c.injuries), (1, 3))
        self.assertAlmostEqual(c.per_100_power_units(30), 10.0)
        self.assertIsNone(c.per_100_power_units(0))


class FlagTest(unittest.TestCase):
    def carrier(self, **kw):
        base = {"dot_number": "123", "legal_name": "TEST CO", "status_code": "A", "power_units": "10",
                "mcs150_date": "20260101", "add_date": "20100101", "safety_rating": "S"}
        base.update(kw)
        return Carrier.from_census(base)

    def summary(self, veh=(100, 10), drv=(100, 2), hm=(0, 0)):
        s = InspectionSummary(total=max(veh[0], drv[0]))
        s.vehicle, s.driver, s.hazmat = OOSStat(*veh), OOSStat(*drv), OOSStat(*hm)
        return s

    def codes(self, carrier, summary, crashes=None, orders=()):
        return {f.code for f in evaluate(carrier, summary, crashes or CrashSummary(), list(orders), END, settings())}

    def test_clean_carrier_is_low(self):
        s = self.summary()
        flags = evaluate(self.carrier(), s, CrashSummary(), [], END, settings())
        self.assertEqual(flags, [])
        self.assertEqual(overall(flags, s), "Low")

    def test_rates(self):
        self.assertIn("vehicle_oos_above_avg", self.codes(self.carrier(), self.summary(veh=(100, 30))))
        self.assertIn("vehicle_oos_high", self.codes(self.carrier(), self.summary(veh=(100, 45))))
        self.assertIn("driver_oos_high", self.codes(self.carrier(), self.summary(drv=(50, 14))))
        small = self.codes(self.carrier(), self.summary(veh=(3, 3)))
        self.assertIn("vehicle_oos_small_sample", small)
        self.assertNotIn("vehicle_oos_high", small)

    def test_rating_status_and_registration(self):
        self.assertIn("rating_unsatisfactory", self.codes(self.carrier(safety_rating="U"), self.summary()))
        self.assertIn("rating_conditional", self.codes(self.carrier(safety_rating="C"), self.summary()))
        self.assertIn("not_rated", self.codes(self.carrier(safety_rating=""), self.summary()))
        self.assertIn("not_active", self.codes(self.carrier(status_code="I"), self.summary()))
        self.assertIn("mcs150_stale", self.codes(self.carrier(mcs150_date="20240101"), self.summary()))
        self.assertIn("new_entrant", self.codes(self.carrier(add_date="20260601"), self.summary()))

    def test_orders_and_crashes(self):
        orders = parse_oos_orders([
            {"oos_date": "2026-10-01", "oos_reason": "Denial of Access", "status": "ACTIVE"},
            {"oos_date": "2025-01-01", "oos_reason": "Intrastate Out of Service", "status": "INACTIVE"},
        ])
        codes = self.codes(self.carrier(), self.summary(), CrashSummary(fatal=1), orders)
        self.assertTrue({"oos_order_active", "oos_order_past", "fatal_crash"} <= codes)
        flags = evaluate(self.carrier(), self.summary(), CrashSummary(), orders, END, settings())
        self.assertEqual(overall(flags, self.summary()), "High")
        self.assertEqual(flags[0].level, "high")   # sorted high first

    def test_no_inspections(self):
        s = InspectionSummary()
        flags = evaluate(self.carrier(), s, CrashSummary(), [], END, settings())
        self.assertIn("no_inspections", {f.code for f in flags})
        self.assertEqual(overall(flags, s), "Not enough data")


class QueryTest(unittest.TestCase):
    def test_build_report_queries_and_window(self):
        src = SampleSource()
        r = build_report(src, "USDOT 9900002", as_of=as_of(), settings=settings())
        self.assertEqual(r.carrier.legal_name, "EXAMPLE HAULERS INC")
        datasets = [c[0] for c in src.calls]
        self.assertEqual(datasets, [CENSUS, INSPECTIONS, CRASHES, OOS_ORDERS])
        where = src.calls[1][1]["$where"]
        self.assertIn("dot_number=9900002", where)
        self.assertIn("insp_date>'20241218'", where)
        self.assertIn("insp_date<='20261218'", where)
        self.assertIn("dot_number='9900002'", src.calls[2][1]["$where"])   # crash file stores it as text
        # Sample rows include dates outside the window; they must not be counted.
        all_rows = [x for x in src.data[INSPECTIONS] if x["dot_number"] == "9900002"]
        self.assertLess(r.inspections.total, len(all_rows))
        self.assertEqual(r.risk, "Elevated")

    def test_not_found_and_bad_input(self):
        with self.assertRaises(NotFound):
            build_report(SampleSource(), 1234567, as_of=as_of())
        for bad in ("abc", "0", "123456789"):
            with self.assertRaises(ValueError):
                clean_dot(bad)

    def test_search_sanitizes(self):
        src = SampleSource()
        rows = search_by_name(src, "example' OR '1'='1")
        where = src.calls[0][1]["$where"]
        self.assertNotIn("'1'", where)
        self.assertEqual(rows, [])
        self.assertEqual(search_by_name(SampleSource(), "haulers")[0]["dot_number"], "9900002")
        with self.assertRaises(ValueError):
            search_by_name(src, "a")

    def test_paging_and_dedupe(self):
        pages = {0: [{"id": 1}, {"id": 2}], 2: [{"id": 2}, {"id": 3}], 4: [{"id": 4}]}
        fetch = lambda ds, p: pages[p["$offset"]]   # noqa: E731
        rows = get_all(fetch, "x", {"$order": "id"}, page_size=2)
        self.assertEqual(len(rows), 5)
        self.assertEqual([r["id"] for r in dedupe(rows, "id")], [1, 2, 3, 4])

    def test_url(self):
        url = SocrataClient(app_token="").url(INSPECTIONS, {"$where": "dot_number=1 AND insp_date>'20240101'"})
        self.assertTrue(url.startswith("https://data.transportation.gov/resource/fx4q-ay7w.json?%24where="))


class OutputTest(unittest.TestCase):
    def setUp(self):
        self.report = build_report(SampleSource(), 9900001, as_of=as_of(), settings=settings())

    def test_renderers(self):
        self.assertIn("SAMPLE FREIGHT LINES LLC", to_text(self.report))
        self.assertIn("| Vehicle |", to_markdown(self.report))
        d = to_dict(self.report)
        json.dumps(d)
        self.assertEqual(d["risk"], "Low")
        self.assertEqual(to_csv_row(self.report)["dot_number"], 9900001)

    def test_html_escapes(self):
        self.report.carrier.legal_name = "<script>x</script>"
        self.assertNotIn("<script>", report_html(self.report))

    def test_cli_demo_json(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = cli.main(["--demo", "--json", "9900002"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(buf.getvalue())["dot_number"], 9900002)


if __name__ == "__main__":
    unittest.main()
