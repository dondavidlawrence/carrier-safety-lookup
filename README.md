# Carrier Safety Lookup

**[Explore a public USDOT record](https://donalddlawrence.com/carrier-record-explorer.html)** — Searches current published FMCSA census and inspection datasets on demand, shows source dates and reported counts, and links to SAFER. It is not real-time and does not rate or approve carriers.

**[Try the fictional due-diligence and pickup demo](https://donalddlawrence.com/carrier-safety-demo.html)** — Two fictional carrier records and pickup scenarios for training. Not a live lookup or DOT safety rating.

**Browser demo update (Dec. 28, 2026):** The fictional pickup exercise now distinguishes tractor and trailer plate/VIN checks. An unverified equipment mismatch pauses release for human review; an independently verified substitution is ready for a human release decision, not automatic approval. Registration records, GPS, pickup codes and finance checks are simulated; the Python FMCSA lookup is unchanged. [Browser demo source](https://github.com/dondavidlawrence/dondavidlawrence.github.io/blob/main/carrier-safety-demo.html).

![Carrier safety demo screenshot: fictional Example Haulers sample, out-of-service rates and review flags.](docs/live-demo-screenshot-2026-12-22.jpg)

*Screenshot of the fictional browser demo; not a live lookup or actual carrier safety rating.*

Type a USDOT number and get a one-page safety screen for that motor carrier: out-of-service rates against the national average, crashes, safety rating, registration upkeep and any out-of-service orders, with each red flag explained in plain words. It reads FMCSA's public data directly, so it needs no account and no paid data feed.

```
$ python -m carrier_safety --demo 9900002
EXAMPLE HAULERS INC
USDOT 9900002 | MC-900002 | ANDERSON, IN
Status: Active | Operation: Interstate | Power units: 38 | Drivers: 41
Safety rating: Conditional (2024-02-20, Compliance review) | MCS-150 updated: 2024-04-10

RISK: ELEVATED

Roadside inspections, 24 months to 2026-12-18: 91 (45 with no violations)
  Type       Insp   OOS    Rate  Nat avg   (# = carrier, | = national avg)
  Vehicle      48    18   37.5%   22.26%   ############|#######....
  Driver       85     7    8.2%    6.67%   ############|##.........
  Hazmat        0     0     n/a    4.44%   

Crashes, same window: 3 (fatal 1, injury 1, tow-away 1) | 7.9 per 100 power units

Flags:
  [MEDIUM] Safety rating is Conditional.
  [MEDIUM] Vehicle out-of-service rate 37.5% (18 of 48) vs. 22.26% national average: above the average.
  [MEDIUM] Driver out-of-service rate 8.2% (7 of 85) vs. 6.67% national average: above the average.
  [MEDIUM] MCS-150 last updated 2024-04-10, more than 24 months ago. Carriers must update it every 24 months or risk deactivation.
  [INFO  ] 1 crash(es) with a fatality in the window. Crash records don't show who was at fault.

Screening aid built on FMCSA public data. It is not FMCSA's SMS score or a DOT safety rating, and it doesn't show who was at fault in a crash. Confirm on SAFER (safer.fmcsa.dot.gov) before relying on it.
```

> The output above comes from the bundled **fictional** sample carrier (`--demo`). Run it without `--demo` to look up a real carrier.

## Why I built it

Brokers, shippers and fleet managers check a carrier's safety record before they tender freight, approve a new carrier or sign a lease. FMCSA publishes everything needed for that check, but it is spread across separate datasets and the SAFER snapshot shows one carrier at a time with no explanation of what the numbers mean. I built this from the safety side of trucking I've worked in (running a fleet's maintenance program, reviewing dashcam events, training new drivers) to show how a few hundred lines of Python can turn raw federal data into a screen a safety manager can act on, and run it across a whole carrier list at once.

## What it checks

| Check | Flag |
|---|---|
| USDOT status is not Active | High |
| An active New Entrant out-of-service order | High |
| Safety rating Unsatisfactory / Conditional | High / Medium |
| Vehicle, driver or hazmat out-of-service rate above the national average | Medium, or High at 2x the average or more |
| Fewer than 5 inspections behind an above-average rate | Info only (too few to judge) |
| MCS-150 not updated in 24 months ([49 CFR 390.19](https://www.ecfr.gov/current/title-49/subtitle-B/chapter-III/subchapter-B/part-390/subpart-E/section-390.19)) | Medium |
| USDOT number added in the last 18 months (new entrant) | Info |
| No inspections in 24 months, a past out-of-service order, a fatal crash | Info |

The overall result is **High** if any High flag fires, **Elevated** if any Medium flag fires, **Low** if none do, and **Not enough data** when the carrier has no inspections. Thresholds are settings, not hard-coded truths: see `--min-inspections`, `--vehicle-avg`, `--driver-avg` and `--hazmat-avg`.

## Data sources

All four are FMCSA datasets on the U.S. DOT Open Data Portal, listed on [FMCSA's Open Data Program page](https://www.fmcsa.dot.gov/registration/fmcsa-data-dissemination-program) (checked December 18, 2026).

| Dataset | ID | Used for | Updated |
|---|---|---|---|
| Company Census File | `az4n-8mr2` | Name, status, operation, fleet size, safety rating, MCS-150 date | Daily |
| Vehicle Inspection File | `fx4q-ay7w` | Roadside inspections and out-of-service results | Daily |
| Crash File | `aayw-vxb3` | Reportable crashes (fatal, injury, tow-away) | Daily |
| Out of Service Orders | `p2mt-9ige` | New Entrant program out-of-service orders | As issued |

National average out-of-service rates (vehicle 22.26%, driver 6.67%, hazmat 4.44%) are the ones FMCSA's [SAFER Company Snapshot](https://safer.fmcsa.dot.gov/) showed as of November 8, 2026. FMCSA updates them from time to time; the flags above let you pass new values.

## How it counts

It follows the SAFER Company Snapshot's rules so the numbers can be checked against it:

- **Window:** the 24 months before the "as of" date (today unless you pass `--as-of`).
- **Vehicle inspections** are inspection levels 1, 2, 5 and 6; **driver inspections** are levels 1, 2, 3 and 6. An inspection counts as out of service once, however many out-of-service violations it had.
- **Hazmat inspections** are inspections where a hazmat placard was required.
- **Crashes** are grouped the way SAFER groups them: fatal, then injury, then tow-away.

### Checked against SAFER

I compared the counting rules with SAFER for one large carrier, Stevens Transport (USDOT 79466), for the 24 months to November 8, 2026. The open data was read on December 18, 2026, using the same queries this tool runs.

| | Open data (this tool's rules) | SAFER snapshot |
|---|---:|---:|
| Vehicle inspections / OOS | 1,702 / 370 (21.7%) | 1,694 / 367 (21.7%) |
| Driver inspections / OOS | 3,319 / 37 (1.1%) | 3,307 / 37 (1.1%) |
| Hazmat inspections | 26 | 29 |
| Crashes (fatal / injury / tow) | 177 (2 / 58 / 117) | 174 (2 / 57 / 115) |

The rates match. The counts run slightly higher in the open data, most likely because inspections and crashes from that window kept arriving after SAFER's November 8 snapshot. Hazmat inspections run slightly lower, so the hazmat rule here is an approximation of SAFER's.

## Run it

Python 3.10 or later. No packages to install: it uses only the standard library.

```bash
python -m carrier_safety 79466                     # one carrier
python -m carrier_safety 79466 --json              # JSON for other tools
python -m carrier_safety --search "acme trucking"  # find a USDOT number by name
python -m carrier_safety --batch carriers.csv --csv results.csv   # screen a list (USDOT in first column)
python -m carrier_safety --serve                   # local web page at http://127.0.0.1:8000
python -m carrier_safety --demo --serve            # same page with the fictional sample carriers, offline
```

The portal works without a key but rate-limits anonymous requests. For regular or batch use, get a free app token from [data.transportation.gov](https://data.transportation.gov/profile/edit/developer_settings) and set it:

```bash
export SOCRATA_APP_TOKEN=your-token
```

## Tests

```bash
python -m unittest -v
```

18 tests cover the SAFER counting rules (levels, window edges, hazmat), crash grouping, every flag, the exact queries sent to the portal, paging, name-search input cleaning, HTML escaping and the command line. They run offline against the fictional sample data in `carrier_safety/sample_data.json`, which `scripts/make_sample_data.py` generates (USDOT 9900001 and 9900002 are not real carriers).

## Limits

- **Not an SMS score or a rating.** FMCSA's Safety Measurement System weights violations by severity and time and compares carriers in peer groups. This tool doesn't, and it won't match the SMS percentiles shown on FMCSA's website.
- **Crashes don't show fault.** The Crash File includes crashes the carrier could not have prevented. A crash count is context, not a verdict.
- **Small fleets have noisy rates.** A carrier with 4 inspections and 1 out-of-service has a 25% rate; the tool marks that as too few to judge.
- **Data lags and gaps.** Inspections and crashes can be uploaded weeks late, census details are self-reported on the MCS-150, and intrastate carriers may have little federal data.
- **Not legal or compliance advice.** Confirm anything that matters on [SAFER](https://safer.fmcsa.dot.gov/) and with the carrier.

## Project layout

```
carrier_safety/
  client.py     read-only client for the open data portal (retries, paging)
  datasets.py   dataset IDs, code tables, national averages
  lookup.py     builds the queries for one carrier and assembles the report
  metrics.py    out-of-service and crash math
  flags.py      the risk rules
  report.py     text, Markdown, JSON and CSV output
  web.py        one-page local web UI
  sample.py     offline demo source
tests/          unit tests
scripts/        sample data generator
```

## License

MIT. See [LICENSE](LICENSE).

### Project attribution and permissions

Project by Donald Lawrence. The [MIT license](LICENSE) remains unchanged, including its permissions to use, modify, redistribute and sell copies subject to the license notice requirement. Third-party data and materials have their own terms. The separate portfolio site and its branding are not automatically covered by this repository's license. See [portfolio ownership and permissions](https://donalddlawrence.com/permissions.html).
