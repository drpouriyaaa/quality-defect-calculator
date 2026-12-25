# کیفیت‌پرو (KeyfiatPro)

Industrial QA/QC product by Pouria — formerly `quality-defect-calculator`.

Industrial QA/QC product in the making: defect rates, PPM vs target with
alerts, DPMO, sigma level, first-pass yield, Pareto analysis, SPC p-charts,
ISO 2859-1 AQL sampling plans, a Persian RTL dashboard, and NCR/CAPA
tracking with a local web app.

## Run the web app (Persian UI)

```bash
python3 server.py        # http://localhost:8765
```

Live dashboard, inspection entry form and NCR/CAPA pages. Data is stored
in `quality.db` (SQLite); on first run it seeds from `inspection_log.csv`.

## Command line

```bash
python3 main.py                       # report from inspection_log.csv
python3 main.py --dashboard dash.html # Persian dashboard HTML
python3 main.py --spc spc.html        # SPC p-chart report
python3 main.py --aql 3000 2.5        # ISO 2859-1 sampling plan
python3 main.py --opportunities 5     # DPMO with 5 opportunities/unit
python3 -m unittest discover -s tests -v
```

## Layout

- `quality_core.py` — pure, tested metrics (PPM, DPMO, sigma, FPY/RTY,
  Cp/Cpk, p-chart limits, Pareto, PPM status).
- `spc.py` / `spc_report.py` — p-chart subgroups, out-of-control rules,
  SVG chart report.
- `aql.py` — ISO 2859-1 / ANSI-ASQ Z1.4 single-sampling plans.
- `dashboard.py` — Persian RTL dashboard with interactive AQL calculator.
- `store.py` — SQLite storage: inspections, NCR workflow, CAPA actions.
- `server.py` — standard-library web app (no dependencies).
- `main.py` — CSV report generator and CLI entry point.
- `tests/` — unit tests for every module.

## Input format

`inspection_log.csv` columns:
`date,line,part_name,total_inspected,defective_parts,defect_type`
