"""AI quality insights for KeyfiatPro.

Two layers, both free to run:
1. An offline expert engine that reads the factory's own data and
   produces prioritized findings and recommended actions. No internet,
   no API key, works on the factory LAN.
2. An optional LLM layer: if KEYFIATPRO_AI_API_KEY is set, the same
   summary is sent to any OpenAI-compatible endpoint (Groq, OpenRouter,
   Gemini's OpenAI-compatible API, a local Llama server...) for a
   natural-language root-cause narrative. Configure with
   KEYFIATPRO_AI_BASE_URL and KEYFIATPRO_AI_MODEL.
"""

from __future__ import annotations

import json
import os
import urllib.request
from collections import Counter, defaultdict

from main import build_report
from spc import build_subgroups, p_chart, summarize

ROOT_CAUSE_HINTS = {
    "Short_Shot": "بررسی دمای قالب و مذاب، فشار و سرعت تزریق، راهگاه و "
                  "گازگیری قالب؛ کسری تزریق معمولاً از کمبود فشار نگهدارنده "
                  "یا دمای پایین مذاب است.",
    "Sink_Mark": "افزایش فشار و زمان نگهدارنده، بررسی ضخامت دیواره و "
                 "خنک‌کاری یکنواخت قالب.",
    "Dust_Inclusion": "نظافت و ایزولاسیون کابین رنگ، فیلترهای هوا، "
                      "لباس و تردد اپراتورها و یونایزر ضد الکتریسیته ساکن.",
    "Flash_Excess": "بررسی نیروی گیره، سایش و هم‌محوری قالب و دمای مذاب؛ "
                    "پلیسه نشانه‌ی باز شدن جزئی قالب است.",
    "Clip_Damage": "بازبینی طراحی خار، زاویه‌ی خروج از قالب و نحوه‌ی "
                   "جابه‌جایی و بسته‌بندی قطعه.",
    "Orange_Peel": "تنظیم ویسکوزیته و فشار پاشش رنگ، فاصله‌ی گان و "
                   "دمای کابین؛ پوست‌پرتقالی از اتمیزه‌نشدن کافی رنگ است.",
    "Scratch": "بررسی تماس قطعه با سطوح سخت در جابه‌جایی، جداکننده‌های "
               "بسته‌بندی و دستکش اپراتور.",
}


def collect_facts(store):
    rows = store.inspection_rows()
    facts = {"has_data": bool(rows)}
    if not rows:
        return facts
    overall, line_rows, pareto_rows = build_report(rows)
    facts["overall"] = overall
    facts["lines"] = [{"line": l["Line"], "actual_ppm": l["Actual_PPM"],
                       "target_ppm": l["Target_PPM"],
                       "status": l["Status"]} for l in line_rows]
    facts["pareto"] = [{"defect_type": p["defect"],
                        "share_pct": p["share_pct"]} for p in pareto_rows]
    facts["spc"] = {}
    for line, subgroups in build_subgroups(rows).items():
        summary = summarize(p_chart(subgroups))
        summary["out_of_control"] = summary.pop("out_of_control_points")
        facts["spc"][line] = summary
    facts["ncr_summary"] = store.ncr_summary()
    facts["overdue_ncrs"] = store.overdue_ncrs()
    facts["calibration"] = store.calibration_alerts()
    facts["capability"] = [
        {"name": c["name"], "cpk": c["capability"]["cpk"],
         "out_of_spec_pct": c["capability"]["out_of_spec_pct"] or 0.0}
        for c in store.list_characteristics()]
    dates = sorted(r["date"] for r in rows)
    facts["period"] = (dates[0], dates[-1])
    return facts


def expert_insights(facts):
    """Prioritized findings: (severity, title, detail, action)."""
    findings = []
    if not facts.get("has_data"):
        return [("info", "داده‌ای برای تحلیل نیست",
                 "هنوز رکورد بازرسی ثبت نشده است.",
                 "از صفحه‌ی ثبت بازرسی شروع کنید یا داده‌ی دمو را بسازید.")]
    overall = facts["overall"]
    worst = max(facts["lines"], key=lambda l: l["actual_ppm"])
    if worst["status"] == "CRITICAL":
        findings.append((
            "critical",
            f"خط {worst['line']} بحرانی است",
            f"PPM خط {worst['actual_ppm']:,} در برابر هدف "
            f"{worst['target_ppm']:,}؛ یعنی "
            f"{worst['actual_ppm'] / worst['target_ppm']:.1f} برابر هدف.",
            "جلسه‌ی اقدام اصلاحی فوری و جداسازی محصول مشکوک تا تعیین تکلیف."))
    elif worst["status"] == "WARNING":
        findings.append((
            "warning", f"خط {worst['line']} در هشدار است",
            f"PPM {worst['actual_ppm']:,} از هدف {worst['target_ppm']:,} "
            "گذشته است.",
            "پایش روزانه و بررسی علت پیش از بحرانی‌شدن."))
    for line, summary in facts["spc"].items():
        if summary["out_of_control"]:
            findings.append((
                "warning", f"فرآیند {line} خارج از کنترل آماری است",
                f"{summary['out_of_control']} نقطه از "
                f"{summary['subgroups']} زیرگروه قانون‌های SPC را نقض "
                "کرده‌اند؛ یعنی علت خاص در فرآیند هست، نه نوسان طبیعی.",
                "نقاط قرمز نمودار SPC را با رویدادهای همان روزها "
                "(تعویض قالب، مواد، اپراتور) تطبیق دهید."))
    if facts["pareto"]:
        top = facts["pareto"][0]
        hint = ROOT_CAUSE_HINTS.get(top["defect_type"],
                                    "تحلیل علت ریشه‌ای با نمودار ایشیکاوا.")
        findings.append((
            "info", f"عیب اول: {top['defect_type']}",
            f"{top['share_pct']:.1f}٪ از همه‌ی عیوب؛ حذفش PPM کلی را "
            f"حدود {overall['ppm'] * top['share_pct'] / 100:,.0f} واحد "
            "کم می‌کند.",
            hint))
        top3 = sum(p["share_pct"] for p in facts["pareto"][:3])
        if top3 >= 70:
            findings.append((
                "info", "تمرکز عیوب بالاست",
                f"سه عیب اول {top3:.0f}٪ کل عیوب را می‌سازند؛ قانون "
                "پارتو یعنی تمرکز روی همین سه عیب بیشترین اثر را دارد.",
                "برای هر سه عیب یک اقدام اصلاحی با مسئول و سررسید تعریف کنید."))
    for char in facts["capability"]:
        if char["cpk"] is not None and char["cpk"] < 1.33:
            findings.append((
                "critical" if char["cpk"] < 1.0 else "warning",
                f"توانایی فرآیند «{char['name']}» کافی نیست",
                f"Cpk برابر {char['cpk']:.2f} و "
                f"{char['out_of_spec_pct']:.1f}٪ اندازه‌گیری‌ها خارج از "
                "مشخصات‌اند.",
                "مرکز کردن فرآیند روی هدف و کاهش پراکندگی؛ تا رسیدن به "
                "Cpk حداقل ۱٫۳۳ بازرسی را تشدید کنید."))
    overdue = facts["overdue_ncrs"]
    if overdue:
        findings.append((
            "critical", f"{len(overdue)} عدم انطباق سررسیدگذشته",
            "شماره‌ها: " + "، ".join(n["number"] for n in overdue[:5]),
            "پیگیری فوری مسئول‌ها؛ سررسید گذشته در ممیزی مشتری یافته‌ی "
            "عمده می‌شود."))
    cal = facts["calibration"]
    if cal["overdue"]:
        names = "، ".join(i["code"] for i in cal["overdue"])
        findings.append((
            "critical", "تجهیز اندازه‌گیری سررسیدگذشته",
            f"تجهیزهای {names} از سررسید کالیبراسیون گذشته‌اند؛ "
            "اندازه‌گیری با آن‌ها در ممیزی IATF یافته است.",
            "کالیبراسیون فوری یا خارج‌کردن از سرویس تا انجام کالیبراسیون."))
    if not findings:
        findings.append((
            "ok", "همه‌چیز تحت کنترل است",
            f"PPM کلی {overall['ppm']:,} و سیگما {overall['sigma']:.2f}؛ "
            "خط بحرانی، فرآیند خارج از کنترل یا سررسید گذشته‌ای نیست.",
            "همین روند را نگه دارید و هدف PPM را یک پله سخت‌تر کنید."))
    order = {"critical": 0, "warning": 1, "info": 2, "ok": 3}
    return sorted(findings, key=lambda f: order[f[0]])


def facts_summary_text(facts):
    if not facts.get("has_data"):
        return "No inspection data."
    o = facts["overall"]
    lines = "; ".join(
        f"{l['line']} PPM {l['actual_ppm']} (target {l['target_ppm']}, "
        f"{l['status']})" for l in facts["lines"])
    pareto = "; ".join(
        f"{p['defect_type']} {p['share_pct']:.1f}%"
        for p in facts["pareto"][:5])
    return (f"Period {facts['period'][0]} to {facts['period'][1]}. "
            f"Overall PPM {o['ppm']}, sigma {o['sigma']:.2f}, "
            f"FPY {o['fpy_pct']:.2f}%. Lines: {lines}. "
            f"Top defects: {pareto}. "
            f"NCR summary: {facts['ncr_summary']}. "
            f"Overdue calibrations: "
            f"{len(facts['calibration']['overdue'])}.")


def llm_narrative(facts, timeout=30):
    """Optional natural-language analysis via an OpenAI-compatible API.

    Returns None when no API key is configured; raises on HTTP errors
    so the caller can fall back to the offline expert engine.
    """
    api_key = os.environ.get("KEYFIATPRO_AI_API_KEY")
    if not api_key:
        return None
    base = os.environ.get("KEYFIATPRO_AI_BASE_URL",
                          "https://api.groq.com/openai/v1")
    model = os.environ.get("KEYFIATPRO_AI_MODEL", "llama-3.3-70b-versatile")
    payload = {
        "model": model,
        "messages": [
            {"role": "system",
             "content": "You are a senior automotive quality engineer. "
                        "Answer in Persian. Give a concise root-cause "
                        "analysis and three prioritized corrective "
                        "actions based only on the data provided."},
            {"role": "user", "content": facts_summary_text(facts)},
        ],
        "temperature": 0.3,
    }
    request = urllib.request.Request(
        base.rstrip("/") + "/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {api_key}"},
        method="POST")
    with urllib.request.urlopen(request, timeout=timeout) as response:
        data = json.loads(response.read().decode("utf-8"))
    return data["choices"][0]["message"]["content"]
