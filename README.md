# quality-defect-calculator

Industrial QA/QC analytics: defect rates, PPM vs target with alerts,
DPMO, sigma level, first-pass yield and Pareto analysis per production line.

## Run

```bash
python3 main.py                      # uses inspection_log.csv
python3 main.py --opportunities 5    # DPMO with 5 opportunities per unit
python3 -m unittest discover -s tests -v
```

## Layout

- `quality_core.py` — pure, tested metric calculations (PPM, DPMO, sigma,
  FPY/RTY, Cp/Cpk, p-chart limits, Pareto, PPM status).
- `main.py` — loads and validates `inspection_log.csv`, prints the report
  and exports `quality_summary_report.csv`.
- `tests/` — unit tests for the calculation core.

## Input format

`inspection_log.csv` columns:
`date,line,part_name,total_inspected,defective_parts,defect_type`
