"""A one-page local web UI using only the Python standard library."""
from __future__ import annotations

import html
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, urlparse

from .client import DataError
from .lookup import NotFound, build_report, search_by_name
from .report import DISCLAIMER

PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Carrier safety lookup</title>
<style>
body{{font-family:system-ui,sans-serif;max-width:820px;margin:2rem auto;padding:0 1rem;color:#1b2533;line-height:1.5}}
h1{{font-size:1.4rem;margin-bottom:.2rem}} .sub{{color:#5b6675;margin-top:0}}
form{{display:flex;gap:.5rem;margin:1.2rem 0}} input{{flex:1;padding:.6rem;font-size:1rem;border:1px solid #b8c2cf;border-radius:6px}}
button{{padding:.6rem 1rem;font-size:1rem;background:#1f3a5f;color:#fff;border:0;border-radius:6px;cursor:pointer}}
.card{{background:#f4f6f9;border-radius:6px;padding:1rem 1.2rem;margin:1rem 0}}
.risk{{display:inline-block;padding:.15rem .6rem;border-radius:4px;font-weight:600;color:#fff}}
.High{{background:#b42318}} .Elevated{{background:#b54708}} .Low{{background:#067647}} .Not{{background:#5b6675}}
table{{border-collapse:collapse;width:100%;margin:.6rem 0}} th,td{{text-align:right;padding:.35rem .5rem;border-bottom:1px solid #dde3ea}}
th:first-child,td:first-child{{text-align:left}}
.bar{{position:relative;height:10px;background:#dde3ea;border-radius:5px;min-width:120px}}
.bar span{{position:absolute;left:0;top:0;bottom:0;background:#1f3a5f;border-radius:5px}}
.bar i{{position:absolute;top:-3px;bottom:-3px;width:2px;background:#b42318}}
.flag{{margin:.3rem 0}} .lvl{{font-size:.75rem;font-weight:700;padding:.05rem .4rem;border-radius:3px;margin-right:.4rem;color:#fff}}
.lvl.high{{background:#b42318}} .lvl.medium{{background:#b54708}} .lvl.info{{background:#5b6675}}
.note{{font-size:.85rem;color:#5b6675;margin-top:1.5rem}} .err{{color:#b42318}}
</style></head><body>
<h1>Carrier safety lookup</h1><p class="sub">Out-of-service rates, crashes and red flags from FMCSA's public data.{demo}</p>
<form method="get"><input name="q" value="{q}" placeholder="USDOT number or carrier name" autofocus><button>Look up</button></form>
{body}
<p class="note">{disclaimer}</p></body></html>"""


def _bar(rate, avg):
    if rate is None:
        return ""
    scale = max(rate, (avg or 0) * 2, 1.0)
    mark = f'<i style="left:{100 * avg / scale:.1f}%" title="national average"></i>' if avg else ""
    return f'<div class="bar"><span style="width:{100 * rate / scale:.1f}%"></span>{mark}</div>'


def report_html(r) -> str:
    c = r.carrier
    e = html.escape
    rows = ""
    for kind in ("vehicle", "driver", "hazmat"):
        s = getattr(r.inspections, kind)
        avg = r.settings.national_avg.get(kind)
        rate = "n/a" if s.rate is None else f"{s.rate:.1f}%"
        rows += (f"<tr><td>{kind.capitalize()}</td><td>{s.inspections}</td><td>{s.out_of_service}</td><td>{rate}</td>"
                 f"<td>{'' if avg is None else f'{avg:.2f}%'}</td><td>{_bar(s.rate, avg)}</td></tr>")
    flags = "".join(f'<div class="flag"><span class="lvl {f.level}">{f.level.upper()}</span>{e(f.message)}</div>'
                    for f in r.flags) or "<div>None.</div>"
    cr = r.crashes
    rating = c.rating_text + (f" ({c.safety_rating_date.isoformat()})" if c.safety_rating_date else "")
    return f"""<div class="card">
<h2 style="margin:.2rem 0">{e(c.legal_name)}{f' <small>DBA {e(c.dba_name)}</small>' if c.dba_name else ''}</h2>
<div>USDOT {c.dot_number}{f' · {e(c.docket)}' if c.docket else ''} · {e(c.city)}, {e(c.state)}</div>
<p><span class="risk {r.risk.split()[0]}">Risk: {e(r.risk)}</span></p>
<div>Status: {e(c.status_text)} · {e(c.operation_text)} · {c.power_units} power units · {c.drivers} drivers{' · Hazmat' if c.hazmat else ''}</div>
<div>Safety rating: {e(rating)} · MCS-150 updated: {c.mcs150_date.isoformat() if c.mcs150_date else 'n/a'}</div>
<h3>Roadside inspections, 24 months to {r.as_of.isoformat()}: {r.inspections.total}</h3>
<table><tr><th>Type</th><th>Inspections</th><th>Out of service</th><th>Rate</th><th>National avg</th><th>Rate vs. average (red line)</th></tr>{rows}</table>
<h3>Crashes: {cr.total}</h3><div>Fatal {cr.fatal} · Injury {cr.injury} · Tow-away {cr.tow}</div>
<h3>Flags</h3>{flags}</div>"""


def serve(source, settings, port: int = 8000, as_of=None, demo: bool = False) -> None:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            url = urlparse(self.path)
            if url.path != "/":
                self.send_error(404)
                return
            q = parse_qs(url.query).get("q", [""])[0].strip()[:80]
            body = ""
            try:
                if q and sum(ch.isdigit() for ch in q) == len(q.replace(" ", "")):
                    body = report_html(build_report(source, q, as_of=as_of, settings=settings))
                elif q:
                    rows = search_by_name(source, q)
                    items = "".join(
                        f'<li><a href="/?q={quote(str(r.get("dot_number", "")))}">{html.escape(r.get("legal_name", ""))}</a> '
                        f'· USDOT {html.escape(str(r.get("dot_number", "")))} · {html.escape(r.get("phy_city", ""))}, '
                        f'{html.escape(r.get("phy_state", ""))} · {html.escape(str(r.get("power_units", "0")))} power units</li>'
                        for r in rows)
                    body = f'<div class="card"><ul>{items}</ul></div>' if items else '<p>No carriers matched.</p>'
            except (NotFound, ValueError, DataError) as err:
                body = f'<p class="err">{html.escape(str(err))}</p>'
            demo_note = " <b>Demo mode: fictional sample carriers 9900001 and 9900002.</b>" if demo else ""
            page = PAGE.format(q=html.escape(q), body=body, disclaimer=html.escape(DISCLAIMER), demo=demo_note)
            data = page.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    print(f"Carrier safety lookup running at http://127.0.0.1:{port}  (Ctrl+C to stop)")
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
