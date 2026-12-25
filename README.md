# KeyfiatPro — Industrial QA/QC Platform

**A complete quality-assurance and quality-control system for polymer and
automotive-parts factories: PPM control, SPC, AQL sampling, NCR/CAPA,
calibration, audits, and process capability — in one dependency-free
Python application with a bilingual Persian/English interface.**

Built by [Pouria](https://github.com/drpouriyaaa), a quality-assurance
specialist, to replace the scattered Excel files factories still use to
track inspection data — so a quality manager can see, every morning,
which line breached its PPM target, why, and where its corrective
action stands.

![Tests](https://img.shields.io/badge/tests-64%20passing-brightgreen)
![Python](https://img.shields.io/badge/python-3.12-blue)
![Dependencies](https://img.shields.io/badge/dependencies-none-success)
![License](https://img.shields.io/badge/license-proprietary-lightgrey)

![KeyfiatPro dashboard](docs/dashboard.svg)

## Why it exists

In many supplier factories, inspection results live in disconnected
spreadsheets. PPM is calculated late, processes drift out of control
unnoticed, and nonconformances are tracked on paper. KeyfiatPro
centralizes all of it on the factory's own network — no internet, no
cloud, data stays in one SQLite file that can be backed up by copying.

## Features

- **Live dashboard** — overall PPM, DPMO, sigma level, first-pass yield,
  per-line PPM vs. target with OK / Warning / Critical status, Pareto
  analysis of defects, and SPC p-charts.
- **SPC** — variable-limit p-charts with five out-of-control rules
  (3σ, 2-of-3 beyond 2σ, 4-of-5 beyond 1σ, 8 same-side, 6-point trend).
- **AQL acceptance sampling** — ISO 2859-1 / ANSI-ASQ Z1.4 single
  sampling, normal inspection, levels I/II/III and S1–S4, with the
  standard's arrow rules and 100%-inspection fallback.
- **NCR / CAPA workflow** — automatic numbering, status machine
  (open → under review → CAPA → verification → closed), root cause and
  disposition, corrective actions with owners and due dates; an NCR
  cannot close with unfinished actions or without a root cause.
- **Process capability** — characteristic definitions with USL/LSL,
  batch measurement entry, Cp/Cpk, out-of-spec percentage, histogram
  with specification limits.
- **Calibration management** — instrument register, automatic due
  dates, overdue / due-soon alerts, failed instruments taken out of
  service automatically.
- **Audit management** — audit planning (ISO 9001 / IATF 16949),
  findings by clause and severity, open-finding tracking.
- **Multi-user access control** — four roles (admin, quality engineer,
  inspector, viewer), PBKDF2-hashed passwords, revocable sessions,
  last-admin protection.
- **Reports** — RTL Persian Excel workbook and a one-page Persian PDF
  with an embedded font and a hand-written Arabic-script shaping
  engine (no external libraries).
- **AI quality assistant** — an offline expert engine that reads the
  factory's own data and returns prioritized findings with corrective
  actions (critical lines, out-of-control processes, top defects with
  root-cause hints, weak Cpk, overdue NCRs/calibrations). Optionally
  connects to any OpenAI-compatible LLM API (Groq/OpenRouter free
  tiers, local Llama) for a narrative analysis.
- **Bilingual UI** — Persian (RTL) and English (LTR), switchable in
  the navigation bar.
- **Packaging** — PyInstaller desktop build for Windows and Linux with
  an Inno Setup installer script; data lives in the user's app folder.

## Quick start

```bash
git clone https://github.com/drpouriyaaa/quality-defect-calculator.git
cd quality-defect-calculator

python3 seed_demo.py                 # 30 days of realistic demo data
QUALITY_DB=demo.db python3 server.py # http://localhost:8765
# demo logins: admin/demo-admin, quality/demo-quality,
#              inspector/demo-inspector
```

The demo tells a real story: the paint shop's PPM climbs to 43,631
(critical) in the last week, its paint-thickness Cpk is 0.54, two
NCRs are in corrective action, and an overdue caliper shows up as an
internal-audit finding under clause 7.1.5.

Command line:

```bash
python3 main.py                       # report from inspection_log.csv
python3 main.py --dashboard dash.html # dashboard HTML
python3 main.py --spc spc.html        # SPC p-chart report
python3 main.py --aql 3000 2.5        # ISO 2859-1 sampling plan
python3 main.py --excel report.xlsx   # Persian Excel report
python3 main.py --pdf report.pdf      # Persian PDF report
python3 -m unittest discover -s tests # 64 tests
```

## Engineering notes

- **Zero dependencies.** Everything — web server, SQLite storage,
  Excel (OOXML) writer, PDF generator, Persian text shaping — is
  Python standard library. A factory PC needs nothing but Python, or
  the packaged executable.
- **Tested calculation core.** PPM/DPMO/sigma/FPY/Cp/Cpk, SPC rules,
  and the full AQL table are unit-tested against known values
  (e.g. lot 3,000, level II, AQL 2.5 → code K, n=125, Ac=7, Re=8).
- **Validation everywhere.** Impossible data (defective > inspected,
  USL ≤ LSL, closing an NCR early) is rejected with a clear error
  instead of producing a wrong number.
- **Security basics done right.** Salted PBKDF2 password hashing,
  hashed session tokens, role checks on every route, session
  invalidation on deactivation or password reset.

## Architecture

```
quality_core.py   pure metrics: PPM, DPMO, sigma, FPY/RTY, Cp/Cpk, Pareto
spc.py            p-chart subgroups + out-of-control rules
aql.py            ISO 2859-1 sampling tables and arrow resolution
store.py          SQLite: inspections, NCR/CAPA, users, calibration,
                  audits, characteristics/measurements
dashboard.py      RTL dashboard HTML + interactive AQL calculator
server.py         stdlib web app (auth, roles, all modules)
i18n.py           Persian -> English UI translation, RTL/LTR switch
ai_insights.py    offline expert insights + optional LLM narrative
reports.py        Excel + PDF report generation
persian_pdf.py    Arabic-script shaping + embedded-font PDF writer
seed_demo.py      deterministic 30-day sales-demo dataset
app.py            desktop entry point for packaged builds
packaging/        PyInstaller spec + Inno Setup installer
tests/            64 unit tests across every module
```

## Roadmap

- Windows installer release with code signing
- Tightened/reduced AQL inspection and switching rules
- Additional SPC charts (np, c, u, X̄-R, I-MR)
- Mold/machine, scrap and rework dimensions in the data model
- Automatic backup and update channel for factory deployments

## About the author

Pouria is a quality-assurance specialist working on industrial QA/QC,
audits, and corrective action, now building software for the factories
he knows from the inside. KeyfiatPro is both a product in development
for polymer/automotive suppliers and a demonstration of that combined
expertise: domain-correct quality engineering, implemented and tested
end to end.
