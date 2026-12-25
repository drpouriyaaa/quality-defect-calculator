"""Quality report generator.

Reads inspection_log.csv, computes overall and per-line quality metrics
(PPM, DPMO, sigma level, first-pass yield, Pareto) using quality_core,
prints a report and exports quality_summary_report.csv.
"""

import argparse
import csv
import sys
from collections import defaultdict

from quality_core import (
    defect_rate_pct,
    dpmo,
    first_pass_yield,
    pareto,
    ppm,
    ppm_status,
    sigma_level,
)

INPUT_FILE = "inspection_log.csv"
OUTPUT_FILE = "quality_summary_report.csv"

TARGET_PPM = {
    "Injection": 15000,
    "Paint_Shop": 25000,
    "Blow_Molding": 12000,
    "Assembly": 15000,
}
DEFAULT_TARGET_PPM = 20000


def load_inspection_log(path):
    """Load and validate inspection rows; fail loudly on bad data."""
    rows = []
    with open(path, mode="r", encoding="utf-8") as file:
        reader = csv.DictReader(file)
        required = {"date", "line", "part_name", "total_inspected",
                    "defective_parts", "defect_type"}
        missing = required - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"missing columns in {path}: {sorted(missing)}")
        for line_no, row in enumerate(reader, start=2):
            try:
                inspected = int(row["total_inspected"])
                defective = int(row["defective_parts"])
            except (TypeError, ValueError):
                raise ValueError(f"row {line_no}: counts must be integers") from None
            if inspected <= 0 or defective < 0 or defective > inspected:
                raise ValueError(
                    f"row {line_no}: defective ({defective}) must be between "
                    f"0 and inspected ({inspected})"
                )
            rows.append({
                "date": row["date"],
                "line": row["line"],
                "part_name": row["part_name"],
                "inspected": inspected,
                "defective": defective,
                "defect_type": row["defect_type"],
            })
    if not rows:
        raise ValueError(f"no inspection rows found in {path}")
    return rows


def build_report(rows, opportunities_per_unit=1):
    total_inspected = sum(r["inspected"] for r in rows)
    total_defective = sum(r["defective"] for r in rows)

    line_stats = defaultdict(lambda: {"inspected": 0, "defective": 0})
    defect_counts = defaultdict(int)
    for r in rows:
        line_stats[r["line"]]["inspected"] += r["inspected"]
        line_stats[r["line"]]["defective"] += r["defective"]
        defect_counts[r["defect_type"]] += r["defective"]

    overall_dpmo = dpmo(total_defective, total_inspected, opportunities_per_unit)
    overall = {
        "inspected": total_inspected,
        "defective": total_defective,
        "defect_rate_pct": defect_rate_pct(total_defective, total_inspected),
        "ppm": ppm(total_defective, total_inspected),
        "dpmo": overall_dpmo,
        "sigma": sigma_level(overall_dpmo) if overall_dpmo > 0 else None,
        "fpy_pct": first_pass_yield(total_defective, total_inspected) * 100,
    }

    line_rows = []
    for line, data in sorted(line_stats.items()):
        actual_ppm = ppm(data["defective"], data["inspected"])
        target = TARGET_PPM.get(line, DEFAULT_TARGET_PPM)
        line_rows.append({
            "Line": line,
            "Total_Inspected": data["inspected"],
            "Total_Defective": data["defective"],
            "Defect_Rate_Pct": round(defect_rate_pct(data["defective"], data["inspected"]), 2),
            "Actual_PPM": round(actual_ppm),
            "Target_PPM": target,
            "Status": ppm_status(actual_ppm, target),
        })

    return overall, line_rows, pareto(defect_counts)


def print_report(overall, line_rows, pareto_rows, opportunities_per_unit):
    print("\n==================== OVERALL QUALITY REPORT ====================")
    print(f"Total Inspected : {overall['inspected']}")
    print(f"Total Defective : {overall['defective']}")
    print(f"Defect Rate     : {overall['defect_rate_pct']:.2f}%")
    print(f"Overall PPM     : {overall['ppm']:,.0f}")
    print(f"DPMO            : {overall['dpmo']:,.0f} "
          f"({opportunities_per_unit} opportunit"
          f"{'y' if opportunities_per_unit == 1 else 'ies'}/unit)")
    if overall["sigma"] is not None:
        print(f"Sigma Level     : {overall['sigma']:.2f}")
    print(f"First Pass Yield: {overall['fpy_pct']:.2f}%")

    print("\n---------------- LINE PERFORMANCE & ALERTS ---------------------")
    for row in line_rows:
        print(f"{row['Line']:<14} | Actual PPM: {row['Actual_PPM']:>7,} | "
              f"Target: {row['Target_PPM']:>6,} | Status: {row['Status']}")

    print("\n---------------- PARETO ANALYSIS (80/20 RULE) ------------------")
    for row in pareto_rows:
        print(f"{row['defect']:<18} | Count: {row['count']:<3} | "
              f"Share: {row['share_pct']:>5.1f}% | "
              f"Cum. Share: {row['cumulative_pct']:>5.1f}%")


def export_report(line_rows, path):
    fieldnames = ["Line", "Total_Inspected", "Total_Defective",
                  "Defect_Rate_Pct", "Actual_PPM", "Target_PPM", "Status"]
    with open(path, mode="w", newline="", encoding="utf-8") as out_file:
        writer = csv.DictWriter(out_file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(line_rows)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Industrial quality report")
    parser.add_argument("--input", default=INPUT_FILE)
    parser.add_argument("--output", default=OUTPUT_FILE)
    parser.add_argument("--opportunities", type=float, default=1,
                        help="defect opportunities per unit for DPMO (default 1)")
    parser.add_argument("--spc", metavar="PATH",
                        help="also write an SPC p-chart HTML report to PATH")
    parser.add_argument("--aql", nargs=2, metavar=("LOT_SIZE", "AQL"),
                        help="print an ISO 2859-1 sampling plan and exit")
    parser.add_argument("--level", default="II",
                        help="inspection level for --aql (I, II, III, S1-S4)")
    parser.add_argument("--dashboard", metavar="PATH",
                        help="also write the Persian quality dashboard HTML")
    parser.add_argument("--excel", metavar="PATH",
                        help="also write a Persian Excel (.xlsx) report")
    parser.add_argument("--pdf", metavar="PATH",
                        help="also write a one-page PDF quality report")
    args = parser.parse_args(argv)

    if args.aql:
        from aql import sampling_plan
        try:
            plan = sampling_plan(int(args.aql[0]), float(args.aql[1]), args.level)
        except ValueError as exc:
            print(f"[ERROR] {exc}", file=sys.stderr)
            return 1
        print(f"Lot {plan['lot_size']:,}, Level {plan['level']}, "
              f"AQL {plan['aql']}: code {plan['code_letter']}"
              + (f" -> {plan['resolved_code_letter']}"
                 if plan["resolved_code_letter"] != plan["code_letter"] else "")
              + f", sample {plan['sample_size']:,}"
              + (" (100% inspection)" if plan["inspect_all"] else "")
              + f", accept <= {plan['accept']}, reject >= {plan['reject']}")
        return 0

    try:
        rows = load_inspection_log(args.input)
        overall, line_rows, pareto_rows = build_report(rows, args.opportunities)
    except (OSError, ValueError) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1

    print_report(overall, line_rows, pareto_rows, args.opportunities)
    if args.spc:
        from spc_report import render_spc_html
        with open(args.spc, mode="w", encoding="utf-8") as spc_file:
            spc_file.write(render_spc_html(rows))
        print(f"[SUCCESS] SPC p-chart report written to '{args.spc}'")
    if args.dashboard:
        from dashboard import render_dashboard
        with open(args.dashboard, mode="w", encoding="utf-8") as dash_file:
            dash_file.write(render_dashboard(rows, overall, line_rows, pareto_rows))
        print(f"[SUCCESS] Persian dashboard written to '{args.dashboard}'")
    if args.excel:
        from reports import export_excel
        export_excel(args.excel, rows, overall, line_rows, pareto_rows)
        print(f"[SUCCESS] Excel report written to '{args.excel}'")
    if args.pdf:
        from reports import write_pdf
        dates = sorted({r["date"] for r in rows})
        write_pdf(args.pdf, overall, line_rows, pareto_rows,
                  period=f"Period: {dates[0]} to {dates[-1]}")
        print(f"[SUCCESS] PDF report written to '{args.pdf}'")
    export_report(line_rows, args.output)
    print(f"\n[SUCCESS] Summary report exported to '{args.output}'")
    print("================================================================\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
