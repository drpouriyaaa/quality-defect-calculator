"""Persian RTL quality dashboard (self-contained HTML, no dependencies).

Combines overall KPIs, per-line PPM vs target, Pareto analysis, SPC
p-charts and an interactive ISO 2859-1 AQL calculator in one page a
factory team can open in any browser.
"""

from __future__ import annotations

import html
import json

import aql as aql_module
from spc import build_subgroups, p_chart, summarize
from spc_report import _svg_chart

LINE_FA = {
    "Injection": "تزریق پلاستیک",
    "Paint_Shop": "رنگ‌کاری",
    "Blow_Molding": "قالب‌گیری بادی",
    "Assembly": "مونتاژ",
}
DEFECT_FA = {
    "Short_Shot": "کسری تزریق",
    "Sink_Mark": "فرورفتگی",
    "Dust_Inclusion": "ذره‌ی گردوغبار",
    "Flash_Excess": "پلیسه‌ی اضافی",
    "Clip_Damage": "آسیب خار",
    "Orange_Peel": "پوست‌پرتقالی",
    "Scratch": "خراش",
}
STATUS_FA = {"OK": ("مطلوب", "#16a34a"), "WARNING": ("هشدار", "#d97706"),
             "CRITICAL": ("بحرانی", "#dc2626")}


def _fa(name, mapping):
    return mapping.get(name, name)


def _num(value, digits=0):
    return f"{value:,.{digits}f}"


def _pareto_svg(pareto_rows):
    width, height = 760, 300
    pad_l, pad_r, pad_t, pad_b = 48, 48, 24, 64
    plot_w = width - pad_l - pad_r
    plot_h = height - pad_t - pad_b
    max_count = max(r["count"] for r in pareto_rows) or 1
    slot = plot_w / len(pareto_rows)
    bar_w = slot * 0.62

    def y_count(v):
        return pad_t + plot_h * (1 - v / max_count)

    def y_pct(v):
        return pad_t + plot_h * (1 - v / 100)

    parts = [f'<svg viewBox="0 0 {width} {height}" width="100%" role="img" '
             f'aria-label="نمودار پارتو">']
    # 80% reference line
    parts.append(
        f'<line x1="{pad_l}" y1="{y_pct(80):.1f}" x2="{width - pad_r}" '
        f'y2="{y_pct(80):.1f}" stroke="#d97706" stroke-dasharray="5 4"/>'
        f'<text x="{width - pad_r + 6}" y="{y_pct(80) + 4:.1f}" '
        f'font-size="11" fill="#d97706">۸۰٪</text>'
    )
    cum_points = []
    for i, row in enumerate(pareto_rows):
        cx = pad_l + slot * i + slot / 2
        top = y_count(row["count"])
        parts.append(
            f'<rect x="{cx - bar_w / 2:.1f}" y="{top:.1f}" '
            f'width="{bar_w:.1f}" height="{pad_t + plot_h - top:.1f}" '
            f'rx="4" fill="#2563eb"><title>'
            f'{html.escape(_fa(row["defect"], DEFECT_FA))}: {row["count"]} '
            f'({row["share_pct"]:.1f}٪)</title></rect>'
            f'<text x="{cx:.1f}" y="{top - 6:.1f}" font-size="12" '
            f'text-anchor="middle" fill="#111827">{row["count"]}</text>'
            f'<text x="{cx:.1f}" y="{height - pad_b + 18}" font-size="11" '
            f'text-anchor="middle" fill="#374151">'
            f'{html.escape(_fa(row["defect"], DEFECT_FA))}</text>'
        )
        cum_points.append(f"{cx:.1f},{y_pct(row['cumulative_pct']):.1f}")
    parts.append(
        f'<polyline points="{" ".join(cum_points)}" fill="none" '
        f'stroke="#dc2626" stroke-width="2"/>'
    )
    for i, row in enumerate(pareto_rows):
        cx = pad_l + slot * i + slot / 2
        parts.append(
            f'<circle cx="{cx:.1f}" cy="{y_pct(row["cumulative_pct"]):.1f}" '
            f'r="4" fill="#dc2626"><title>تجمعی '
            f'{row["cumulative_pct"]:.1f}٪</title></circle>'
        )
    parts.append("</svg>")
    return "".join(parts)


def _aql_calculator():
    data = {
        "codeTable": [
            {"min": lo, "max": hi, "letters": letters}
            for lo, hi, letters in aql_module._CODE_LETTER_TABLE
        ],
        "sampleSizes": aql_module.SAMPLE_SIZES,
        "codeOrder": aql_module._CODE_ORDER,
        "aqlValues": aql_module.AQL_VALUES,
        "accept": aql_module._ACCEPT_TABLE,
    }
    options = "".join(
        f'<option value="{v}"{" selected" if v == 2.5 else ""}>{v}</option>'
        for v in aql_module.AQL_VALUES
    )
    return f"""
<section class="card">
  <h2>ماشین‌حساب نمونه‌برداری AQL <span class="sub">ISO 2859-1</span></h2>
  <div class="aql-form">
    <label>اندازه‌ی لات <input id="lot" type="number" min="2" value="3000"></label>
    <label>AQL <select id="aql">{options}</select></label>
    <label>سطح بازرسی
      <select id="level">
        <option>I</option><option selected>II</option><option>III</option>
        <option>S1</option><option>S2</option><option>S3</option><option>S4</option>
      </select></label>
    <button id="calc" type="button">محاسبه</button>
  </div>
  <p id="aql-result" class="aql-result"></p>
</section>
<script>
const D = {json.dumps(data)};
function plan(lot, aql, level) {{
  const row = D.codeTable.find(r => lot >= r.min && (r.max === null || lot <= r.max));
  if (!row) return null;
  const letter = row.letters[level];
  const col = D.aqlValues.indexOf(aql);
  let idx = D.codeOrder.indexOf(letter);
  let cell = D.accept[letter][col];
  let resolved = letter;
  if (cell === "down") {{
    for (let j = idx + 1; j < D.codeOrder.length; j++) {{
      if (typeof D.accept[D.codeOrder[j]][col] === "number") {{
        resolved = D.codeOrder[j]; cell = D.accept[resolved][col]; break;
      }}
    }}
  }} else if (cell === "up") {{
    for (let j = idx - 1; j >= 0; j--) {{
      if (typeof D.accept[D.codeOrder[j]][col] === "number") {{
        resolved = D.codeOrder[j]; cell = D.accept[resolved][col]; break;
      }}
    }}
  }}
  const n = D.sampleSizes[resolved];
  return {{letter, resolved, n: Math.min(n, lot), ac: cell, re: cell + 1,
           all: n >= lot}};
}}
function calc() {{
  const lot = parseInt(document.getElementById("lot").value, 10);
  const aql = parseFloat(document.getElementById("aql").value);
  const level = document.getElementById("level").value;
  const el = document.getElementById("aql-result");
  if (!lot || lot < 2) {{ el.textContent = "اندازه‌ی لات باید حداقل ۲ باشد."; return; }}
  const p = plan(lot, aql, level);
  el.textContent = "کد حرفی " + p.letter +
    (p.resolved !== p.letter ? " ← " + p.resolved : "") +
    " | حجم نمونه: " + p.n.toLocaleString("fa-IR") +
    (p.all ? " (بازرسی ۱۰۰٪)" : "") +
    " | پذیرش با حداکثر " + p.ac + " معیوب، رد از " + p.re + " معیوب به بالا";
}}
document.getElementById("calc").addEventListener("click", calc);
calc();
</script>"""


def render_dashboard(rows, overall, line_rows, pareto_rows):
    """Full Persian dashboard HTML for the given inspection data."""
    dates = sorted({r["date"] for r in rows})
    kpis = [
        ("PPM کلی", _num(overall["ppm"])),
        ("سطح سیگما", _num(overall["sigma"], 2) if overall["sigma"] else "—"),
        ("بازدهی عبور اول (FPY)", _num(overall["fpy_pct"], 2) + "٪"),
        ("نرخ عیب", _num(overall["defect_rate_pct"], 2) + "٪"),
        ("بازرسی‌شده", _num(overall["inspected"])),
        ("معیوب", _num(overall["defective"])),
    ]
    kpi_html = "".join(
        f'<div class="kpi"><div class="kpi-value">{v}</div>'
        f'<div class="kpi-label">{label}</div></div>'
        for label, v in kpis
    )

    line_html = ""
    for row in line_rows:
        label, color = STATUS_FA[row["Status"]]
        pct = min(100, row["Actual_PPM"] / row["Target_PPM"] * 100)
        line_html += (
            f'<tr><td>{html.escape(_fa(row["Line"], LINE_FA))}</td>'
            f'<td>{_num(row["Total_Inspected"])}</td>'
            f'<td>{_num(row["Total_Defective"])}</td>'
            f'<td>{_num(row["Actual_PPM"])}</td>'
            f'<td>{_num(row["Target_PPM"])}</td>'
            f'<td><div class="bar"><div class="bar-fill" '
            f'style="width:{pct:.0f}%;background:{color}"></div></div></td>'
            f'<td><span class="badge" style="background:{color}">{label}</span></td></tr>'
        )

    spc_html = ""
    for line, subgroups in sorted(build_subgroups(rows).items()):
        points = p_chart(subgroups)
        summary = summarize(points)
        state = "تحت کنترل" if summary["in_control"] else \
            f'{summary["out_of_control_points"]} نقطه‌ی خارج از کنترل'
        spc_html += (
            f'<div class="spc"><h3>{html.escape(_fa(line, LINE_FA))} '
            f'<span class="sub">{state}</span></h3>'
            f'{_svg_chart(_fa(line, LINE_FA), points)}</div>'
        )

    return f"""<!DOCTYPE html>
<html lang="fa" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>داشبورد تضمین و کنترل کیفیت</title>
<style>
*{{box-sizing:border-box}}
body{{font-family:Tahoma,system-ui,sans-serif;margin:0;background:#f3f4f6;color:#111827}}
header{{background:#1e3a8a;color:#fff;padding:20px 24px}}
header h1{{margin:0;font-size:22px}} header p{{margin:6px 0 0;opacity:.85}}
main{{max-width:1080px;margin:20px auto;padding:0 16px 32px}}
.card{{background:#fff;border-radius:14px;padding:18px;margin-bottom:18px;
box-shadow:0 1px 3px rgba(0,0,0,.08)}}
h2{{margin:0 0 14px;font-size:17px}} h3{{margin:0 0 8px;font-size:15px}}
.sub{{color:#6b7280;font-weight:400;font-size:13px}}
.kpis{{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px}}
.kpi{{background:#eff6ff;border-radius:12px;padding:16px;text-align:center}}
.kpi-value{{font-size:26px;font-weight:700;color:#1e3a8a}}
.kpi-label{{color:#374151;margin-top:4px;font-size:13px}}
table{{width:100%;border-collapse:collapse}}
th,td{{padding:9px 8px;text-align:right;border-bottom:1px solid #e5e7eb}}
th{{color:#6b7280;font-size:13px}}
.bar{{background:#e5e7eb;border-radius:6px;height:10px;min-width:90px}}
.bar-fill{{height:100%;border-radius:6px}}
.badge{{color:#fff;border-radius:999px;padding:2px 12px;font-size:13px}}
.spc{{margin-bottom:18px}}
.aql-form{{display:flex;flex-wrap:wrap;gap:14px;align-items:end}}
.aql-form label{{display:flex;flex-direction:column;gap:5px;font-size:14px}}
.aql-form input,.aql-form select{{padding:8px;border:1px solid #d1d5db;
border-radius:8px;font-family:inherit}}
.aql-form button{{background:#1e3a8a;color:#fff;border:0;border-radius:8px;
padding:9px 22px;font-family:inherit;cursor:pointer}}
.aql-result{{font-size:16px;font-weight:600;color:#1e3a8a;margin:16px 0 0}}
</style></head><body>
<header><h1>داشبورد تضمین و کنترل کیفیت صنعتی</h1>
<p>دوره‌ی داده: {dates[0]} تا {dates[-1]} · {len(rows)} رکورد بازرسی</p></header>
<main>
<section class="card"><div class="kpis">{kpi_html}</div></section>
<section class="card"><h2>عملکرد خطوط تولید <span class="sub">PPM واقعی در برابر هدف</span></h2>
<table><thead><tr><th>خط</th><th>بازرسی‌شده</th><th>معیوب</th><th>PPM واقعی</th>
<th>هدف PPM</th><th>نسبت به هدف</th><th>وضعیت</th></tr></thead>
<tbody>{line_html}</tbody></table></section>
<section class="card"><h2>تحلیل پارتوی عیب‌ها <span class="sub">قانون ۸۰/۲۰</span></h2>
{_pareto_svg(pareto_rows)}</section>
<section class="card"><h2>نمودارهای کنترلی SPC <span class="sub">p-chart هر خط</span></h2>
{spc_html}</section>
{_aql_calculator()}
</main></body></html>"""
