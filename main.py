import csv
from collections import defaultdict

INPUT_FILE = "inspection_log.csv"
OUTPUT_FILE = "quality_summary_report.csv"

TARGET_PPM = {
    "Injection": 15000,
    "Paint_Shop": 25000,
    "Blow_Molding": 12000,
    "Assembly": 15000,
}


def get_status(actual_ppm, target_ppm):
    if actual_ppm <= target_ppm:
        return "OK"
    elif actual_ppm <= target_ppm * 1.25:
        return "WARNING"
    else:
        return "CRITICAL"


total_inspected = 0
total_defective = 0
line_stats = defaultdict(lambda: {"inspected": 0, "defective": 0})
defect_counts = defaultdict(int)

with open(INPUT_FILE, mode="r", encoding="utf-8") as file:
    reader = csv.DictReader(file)
    for row in reader:
        inspected = int(row["total_inspected"])
        defective = int(row["defective_parts"])
        line = row["line"]
        defect_type = row["defect_type"]

        total_inspected += inspected
        total_defective += defective

        line_stats[line]["inspected"] += inspected
        line_stats[line]["defective"] += defective
        defect_counts[defect_type] += defective

overall_rate = (total_defective / total_inspected) * 100
overall_ppm = (total_defective / total_inspected) * 1_000_000

print("\n==================== OVERALL QUALITY REPORT ====================")
print(f"Total Inspected : {total_inspected}")
print(f"Total Defective : {total_defective}")
print(f"Defect Rate     : {overall_rate:.2f}%")
print(f"Overall PPM     : {overall_ppm:,.0f}")

print("\n---------------- LINE PERFORMANCE & ALERTS ---------------------")
report_rows = []
for line, data in line_stats.items():
    actual_ppm = (data["defective"] / data["inspected"]) * 1_000_000
    rate = (data["defective"] / data["inspected"]) * 100
    target = TARGET_PPM.get(line, 20000)
    status = get_status(actual_ppm, target)

    print(
        f"{line:<14} | Actual PPM: {actual_ppm:>7,.0f} | Target: {target:>6,} | Status: {status}"
    )

    report_rows.append({
        "Line": line,
        "Total_Inspected": data["inspected"],
        "Total_Defective": data["defective"],
        "Defect_Rate_Pct": round(rate, 2),
        "Actual_PPM": round(actual_ppm),
        "Target_PPM": target,
        "Status": status,
    })

print("\n---------------- PARETO ANALYSIS (80/20 RULE) ------------------")
sorted_defects = sorted(defect_counts.items(), key=lambda x: x[1], reverse=True)
cumulative_share = 0.0
for defect, count in sorted_defects:
    share = (count / total_defective) * 100
    cumulative_share += share
    print(
        f"{defect:<18} | Count: {count:<3} | Share: {share:>5.1f}% | Cum. Share: {cumulative_share:>5.1f}%"
    )

with open(OUTPUT_FILE, mode="w", newline="", encoding="utf-8") as out_file:
    fieldnames = [
        "Line",
        "Total_Inspected",
        "Total_Defective",
        "Defect_Rate_Pct",
        "Actual_PPM",
        "Target_PPM",
        "Status",
    ]
    writer = csv.DictWriter(out_file, fieldnames=fieldnames)
    writer.writeheader()
    writer.writerows(report_rows)

print(f"\n[SUCCESS] Summary report exported to '{OUTPUT_FILE}'")
print("================================================================\n")