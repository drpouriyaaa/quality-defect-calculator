"""Persian web app: live dashboard, inspection entry, NCR/CAPA tracking.

Standard library only, so a factory can run it with a single command:
    python3 server.py            # http://localhost:8765
Data lives in quality.db (SQLite) next to this file.
"""

from __future__ import annotations

import html
import os
import sys
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from dashboard import DEFECT_FA, LINE_FA, render_dashboard
from main import build_report, load_inspection_log
from ai_insights import collect_facts, expert_insights, llm_narrative
from i18n import translate_html
from store import Store

DB_PATH = os.environ.get("QUALITY_DB", "quality.db")
STATUS_FA = {
    "open": "باز", "under_review": "در بررسی",
    "capa_in_progress": "اقدام اصلاحی در جریان",
    "verification": "راستی‌آزمایی", "closed": "بسته‌شده",
}
SEVERITY_FA = {"minor": "جزئی", "major": "عمده", "critical": "بحرانی"}
DISPOSITION_FA = {
    "": "— تعیین نشده —", "use_as_is": "مصرف همان‌طور که هست",
    "rework": "دوباره‌کاری", "repair": "تعمیر", "scrap": "اسقاط",
    "return_to_supplier": "برگشت به تأمین‌کننده",
    "sort_100": "جداسازی ۱۰۰٪",
}
NEXT_STATUSES = {
    "open": ("under_review", "closed"),
    "under_review": ("capa_in_progress", "closed"),
    "capa_in_progress": ("verification",),
    "verification": ("closed", "capa_in_progress"),
    "closed": ("open",),
}

NAV = ('<nav style="background:#1e3a8a;padding:12px 24px">'
       '<a style="color:#fff;margin-left:18px;text-decoration:none" href="/">داشبورد</a>'
       '<a style="color:#fff;margin-left:18px;text-decoration:none" href="/entry">ثبت بازرسی</a>'
       '<a style="color:#fff;margin-left:18px;text-decoration:none" href="/ncr">عدم انطباق‌ها (NCR)</a>'
       '<a style="color:#fff;margin-left:18px;text-decoration:none" href="/capability">توانایی فرآیند</a>'
       '<a style="color:#fff;margin-left:18px;text-decoration:none" href="/calibration">کالیبراسیون</a>'
       '<a style="color:#fff;margin-left:18px;text-decoration:none" href="/audits">ممیزی‌ها</a>'
       '<a style="color:#fff;margin-left:18px;text-decoration:none" href="/users">مدیریت کاربران</a>'
       '<a style="color:#fff;margin-left:18px;text-decoration:none" href="/ai">دستیار هوشمند</a>'
       '<a style="color:#fff;margin-left:18px;text-decoration:none" href="/lang/en">EN</a>'
       '<a style="color:#fff;margin-left:18px;text-decoration:none" href="/lang/fa">FA</a>'
       '<a style="color:#fff;text-decoration:none" href="/logout">خروج</a></nav>')

ROLE_FA = {"admin": "مدیر سیستم", "quality": "کارشناس کیفیت",
           "inspector": "بازرس", "viewer": "مشاهده‌گر"}


def login_page(error=""):
    note = f'<p class="err">{html.escape(error)}</p>' if error else ""
    return _page("ورود", f"""
<section class="card" style="max-width:420px;margin:60px auto">
<h2>ورود به کیفیت‌پرو</h2>{note}
<form method="post" action="/login"><div class="grid">
<label>نام کاربری <input name="username" required autocomplete="username"></label>
<label>رمز عبور <input name="password" type="password" required
autocomplete="current-password"></label>
</div><button type="submit">ورود</button></form></section>""")


def _page(title, body):
    return (f'<!DOCTYPE html><html lang="fa" dir="rtl"><head>'
            f'<meta charset="utf-8"><meta name="viewport" '
            f'content="width=device-width, initial-scale=1">'
            f'<title>{html.escape(title)}</title><style>'
            'body{font-family:Tahoma,system-ui,sans-serif;margin:0;'
            'background:#f3f4f6;color:#111827}'
            'main{max-width:960px;margin:20px auto;padding:0 16px 32px}'
            '.card{background:#fff;border-radius:14px;padding:18px;'
            'margin-bottom:18px;box-shadow:0 1px 3px rgba(0,0,0,.08)}'
            'label{display:flex;flex-direction:column;gap:5px;font-size:14px}'
            'input,select,textarea{padding:8px;border:1px solid #d1d5db;'
            'border-radius:8px;font-family:inherit}'
            '.grid{display:grid;grid-template-columns:repeat(auto-fit,'
            'minmax(180px,1fr));gap:14px}'
            'button{background:#1e3a8a;color:#fff;border:0;border-radius:8px;'
            'padding:10px 26px;font-family:inherit;cursor:pointer;margin-top:14px}'
            'table{width:100%;border-collapse:collapse}'
            'th,td{padding:8px;text-align:right;border-bottom:1px solid #e5e7eb}'
            '.err{color:#dc2626}.ok{color:#16a34a}'
            f'</style></head><body>{NAV}<main>{body}</main></body></html>')


def _options(mapping, selected=""):
    return "".join(
        f'<option value="{html.escape(k)}"'
        f'{" selected" if k == selected else ""}>{html.escape(v)}</option>'
        for k, v in mapping.items()
    )


def entry_page(message="", error=""):
    note = (f'<p class="ok">{html.escape(message)}</p>' if message else
            f'<p class="err">{html.escape(error)}</p>' if error else "")
    return _page("ثبت بازرسی", f"""
<section class="card"><h2>ثبت رکورد بازرسی</h2>{note}
<form method="post" action="/entry"><div class="grid">
<label>تاریخ <input name="date" type="date" required></label>
<label>خط تولید <select name="line">{_options(LINE_FA)}</select></label>
<label>نام قطعه <input name="part_name" required></label>
<label>شیفت <input name="shift"></label>
<label>اپراتور <input name="operator"></label>
<label>تعداد بازرسی‌شده <input name="total_inspected" type="number" min="1" required></label>
<label>تعداد معیوب <input name="defective_parts" type="number" min="0" required></label>
<label>نوع عیب <select name="defect_type">{_options(DEFECT_FA)}</select></label>
</div><button type="submit">ثبت</button></form></section>""")


def ncr_page(store, message="", error=""):
    note = (f'<p class="ok">{html.escape(message)}</p>' if message else
            f'<p class="err">{html.escape(error)}</p>' if error else "")
    summary = store.ncr_summary()
    rows = ""
    for ncr in store.list_ncrs():
        rows += (
            f'<tr><td><a href="/ncr/{ncr["id"]}">{html.escape(ncr["number"])}</a></td>'
            f'<td>{html.escape(LINE_FA.get(ncr["line"], ncr["line"]))}</td>'
            f'<td>{html.escape(ncr["part_name"])}</td>'
            f'<td>{html.escape(DEFECT_FA.get(ncr["defect_type"], ncr["defect_type"]))}</td>'
            f'<td>{SEVERITY_FA.get(ncr["severity"], ncr["severity"])}</td>'
            f'<td>{STATUS_FA.get(ncr["status"], ncr["status"])}</td>'
            f'<td>{html.escape(ncr["owner"] or "—")}</td>'
            f'<td>{html.escape(ncr["due_date"] or "—")}</td></tr>'
        )
    return _page("عدم انطباق‌ها", f"""
<section class="card"><h2>عدم انطباق‌ها (NCR)</h2>{note}
<p>باز: {summary['open']} · اقدام اصلاحی در جریان: {summary['capa_in_progress']}
· بسته‌شده: {summary['closed']} · <strong>سررسید گذشته: {summary['overdue']}</strong></p>
<table><thead><tr><th>شماره</th><th>خط</th><th>قطعه</th><th>عیب</th>
<th>شدت</th><th>وضعیت</th><th>مسئول</th><th>سررسید</th></tr></thead>
<tbody>{rows or '<tr><td colspan="8">هنوز عدم انطباقی ثبت نشده است.</td></tr>'}</tbody>
</table></section>
<section class="card"><h2>ثبت عدم انطباق جدید</h2>
<form method="post" action="/ncr"><div class="grid">
<label>خط تولید <select name="line">{_options(LINE_FA)}</select></label>
<label>نام قطعه <input name="part_name" required></label>
<label>نوع عیب <select name="defect_type">{_options(DEFECT_FA)}</select></label>
<label>تعداد درگیر <input name="quantity_affected" type="number" min="0" value="0"></label>
<label>شدت <select name="severity">{_options(SEVERITY_FA, "major")}</select></label>
<label>مسئول <input name="owner"></label>
<label>سررسید <input name="due_date" type="date"></label>
<label>توضیح <input name="description"></label>
</div><button type="submit">ثبت NCR</button></form></section>""")


def ncr_detail_page(store, ncr_id, message="", error=""):
    ncr = store.get_ncr(ncr_id)
    note = (f'<p class="ok">{html.escape(message)}</p>' if message else
            f'<p class="err">{html.escape(error)}</p>' if error else "")
    action_rows = ""
    for act in ncr["actions"]:
        state = f'انجام‌شده ({html.escape(act["done_date"] or "")})' \
            if act["done"] else "در جریان"
        complete = "" if act["done"] else f"""
<form method="post" action="/ncr/{ncr_id}/capa-complete">
<input type="hidden" name="action_id" value="{act["id"]}">
<button type="submit" style="margin:0;padding:6px 14px">انجام شد</button></form>"""
        action_rows += (
            f'<tr><td>{html.escape(act["action"])}</td>'
            f'<td>{html.escape(act["owner"] or "—")}</td>'
            f'<td>{html.escape(act["due_date"] or "—")}</td>'
            f'<td>{state}</td><td>{complete}</td></tr>')
    next_options = {s: STATUS_FA[s] for s in NEXT_STATUSES[ncr["status"]]}
    return _page(ncr["number"], f"""
<section class="card"><h2>{html.escape(ncr["number"])}</h2>{note}
<p>خط: {html.escape(LINE_FA.get(ncr["line"], ncr["line"]))} ·
قطعه: {html.escape(ncr["part_name"])} ·
عیب: {html.escape(DEFECT_FA.get(ncr["defect_type"], ncr["defect_type"]))} ·
شدت: {SEVERITY_FA.get(ncr["severity"], ncr["severity"])} ·
تعداد درگیر: {ncr["quantity_affected"]}</p>
<p>وضعیت: <strong>{STATUS_FA.get(ncr["status"], ncr["status"])}</strong> ·
مسئول: {html.escape(ncr["owner"] or "—")} ·
سررسید: {html.escape(ncr["due_date"] or "—")} ·
تعیین تکلیف: {DISPOSITION_FA.get(ncr["disposition"] or "", ncr["disposition"])}</p>
<p>توضیح: {html.escape(ncr["description"] or "—")}</p>
<p>علت ریشه‌ای: {html.escape(ncr["root_cause"] or "— هنوز ثبت نشده —")}</p>
</section>
<section class="card"><h2>تغییر وضعیت و تعیین تکلیف</h2>
<form method="post" action="/ncr/{ncr_id}/status"><div class="grid">
<label>وضعیت بعدی <select name="status">{_options(next_options)}</select></label>
<label>تعیین تکلیف <select name="disposition">
{_options(DISPOSITION_FA, ncr["disposition"] or "")}</select></label>
<label>علت ریشه‌ای <input name="root_cause"
value="{html.escape(ncr["root_cause"] or "", quote=True)}"></label>
</div><button type="submit">ثبت</button></form>
<p style="color:#6b7280;font-size:13px">بستن NCR بدون علت ریشه‌ای یا با
اقدام اصلاحی ناتمام ممکن نیست.</p></section>
<section class="card"><h2>اقدام‌های اصلاحی (CAPA)</h2>
<table><thead><tr><th>اقدام</th><th>مسئول</th><th>سررسید</th>
<th>وضعیت</th><th></th></tr></thead>
<tbody>{action_rows or '<tr><td colspan="5">هنوز اقدامی ثبت نشده است.</td></tr>'}</tbody>
</table>
<form method="post" action="/ncr/{ncr_id}/capa"><div class="grid">
<label>اقدام اصلاحی <input name="action" required></label>
<label>مسئول <input name="owner"></label>
<label>سررسید <input name="due_date" type="date"></label>
</div><button type="submit">افزودن اقدام</button></form></section>
<p><a href="/ncr">← بازگشت به فهرست عدم انطباق‌ها</a></p>""")


RESULT_FA = {"pass": "قبول", "fail": "مردود", "adjusted": "تنظیم و قبول"}
AUDIT_STATUS_FA = {"planned": "برنامه‌ریزی‌شده", "in_progress": "در جریان",
                   "completed": "انجام‌شده"}


def calibration_page(store, message="", error=""):
    from datetime import date as _date
    today = _date.today().isoformat()
    alerts = store.calibration_alerts()
    note = (f'<p class="ok">{html.escape(message)}</p>' if message else
            f'<p class="err">{html.escape(error)}</p>' if error else "")
    rows = ""
    for inst in store.list_instruments():
        if inst["status"] != "in_service":
            state = '<span class="err">خارج از سرویس</span>'
        elif inst["next_due"] and inst["next_due"] < today:
            state = '<span class="err">سررسید گذشته</span>'
        elif inst in alerts["due_soon"]:
            state = '<span style="color:#d97706">نزدیک سررسید</span>'
        else:
            state = '<span class="ok">معتبر</span>'
        rows += f"""
<tr><td>{html.escape(inst["code"])}</td><td>{html.escape(inst["name"])}</td>
<td>{html.escape(inst["location"] or "—")}</td>
<td>{inst["interval_months"]} ماه</td>
<td>{html.escape(inst["last_calibrated"] or "—")}</td>
<td>{html.escape(inst["next_due"] or "—")}</td><td>{state}</td>
<td><form method="post" action="/calibration/record" style="display:flex;gap:6px">
<input type="hidden" name="instrument_id" value="{inst["id"]}">
<input name="date" type="date" required>
<select name="result">{_options(RESULT_FA)}</select>
<button type="submit" style="margin:0;padding:6px 14px">ثبت کالیبراسیون</button>
</form></td></tr>"""
    return _page("کالیبراسیون", f"""
<section class="card"><h2>کالیبراسیون تجهیزات اندازه‌گیری</h2>{note}
<p>سررسید گذشته: <strong>{len(alerts["overdue"])}</strong> ·
نزدیک سررسید (۳۰ روز آینده): <strong>{len(alerts["due_soon"])}</strong></p>
<table><thead><tr><th>کد</th><th>نام تجهیز</th><th>محل</th><th>دوره</th>
<th>آخرین کالیبراسیون</th><th>سررسید بعدی</th><th>وضعیت</th>
<th>ثبت کالیبراسیون جدید</th></tr></thead>
<tbody>{rows or '<tr><td colspan="8">هنوز تجهیزی ثبت نشده است.</td></tr>'}</tbody>
</table></section>
<section class="card"><h2>تجهیز جدید</h2>
<form method="post" action="/calibration"><div class="grid">
<label>کد تجهیز <input name="code" required></label>
<label>نام تجهیز <input name="name" required></label>
<label>محل استقرار <input name="location"></label>
<label>دوره‌ی کالیبراسیون (ماه) <input name="interval_months" type="number"
min="1" value="12" required></label>
<label>تاریخ آخرین کالیبراسیون <input name="last_calibrated" type="date"></label>
</div><button type="submit">ثبت تجهیز</button></form></section>""")


def audits_page(store, message="", error=""):
    note = (f'<p class="ok">{html.escape(message)}</p>' if message else
            f'<p class="err">{html.escape(error)}</p>' if error else "")
    sections = ""
    for audit in store.list_audits():
        finding_rows = ""
        for f in audit["findings"]:
            close = "" if f["status"] == "closed" else f"""
<form method="post" action="/audits/finding-close">
<input type="hidden" name="finding_id" value="{f["id"]}">
<button type="submit" style="margin:0;padding:6px 14px">بستن</button></form>"""
            finding_rows += (
                f'<tr><td>{html.escape(f["clause"] or "—")}</td>'
                f'<td>{html.escape(f["finding"])}</td>'
                f'<td>{SEVERITY_FA.get(f["severity"], f["severity"])}</td>'
                f'<td>{html.escape(f["due_date"] or "—")}</td>'
                f'<td>{"باز" if f["status"] == "open" else "بسته‌شده"}</td>'
                f'<td>{close}</td></tr>')
        sections += f"""
<section class="card"><h3>{html.escape(audit["title"])}</h3>
<p>{html.escape(audit["standard"])} · حوزه: {html.escape(audit["area"] or "—")} ·
ممیز: {html.escape(audit["auditor"] or "—")} ·
تاریخ برنامه: {html.escape(audit["planned_date"] or "—")} ·
وضعیت: <strong>{AUDIT_STATUS_FA.get(audit["status"], audit["status"])}</strong> ·
یافته‌ی باز: {audit["open_findings"]}</p>
<table><thead><tr><th>بند استاندارد</th><th>یافته</th><th>شدت</th>
<th>سررسید</th><th>وضعیت</th><th></th></tr></thead>
<tbody>{finding_rows or '<tr><td colspan="6">یافته‌ای ثبت نشده است.</td></tr>'}</tbody>
</table>
<form method="post" action="/audits/finding"><div class="grid">
<input type="hidden" name="audit_id" value="{audit["id"]}">
<label>بند استاندارد <input name="clause" placeholder="مثل 7.1.5"></label>
<label>یافته <input name="finding" required></label>
<label>شدت <select name="severity">{_options(SEVERITY_FA)}</select></label>
<label>سررسید اقدام <input name="due_date" type="date"></label>
</div><button type="submit">افزودن یافته</button></form>
<form method="post" action="/audits/status" style="display:flex;gap:6px;margin-top:10px">
<input type="hidden" name="audit_id" value="{audit["id"]}">
<select name="status">{_options(AUDIT_STATUS_FA, audit["status"])}</select>
<button type="submit" style="margin:0;padding:6px 14px">ثبت وضعیت ممیزی</button>
</form></section>"""
    return _page("ممیزی‌ها", f"""
<section class="card"><h2>ممیزی‌ها</h2>{note}
<form method="post" action="/audits"><div class="grid">
<label>عنوان ممیزی <input name="title" required></label>
<label>استاندارد <input name="standard" value="ISO 9001"></label>
<label>حوزه / فرآیند <input name="area"></label>
<label>ممیز <input name="auditor"></label>
<label>تاریخ برنامه <input name="planned_date" type="date"></label>
</div><button type="submit">برنامه‌ریزی ممیزی</button></form></section>
{sections}""")


def _histogram_svg(char):
    values = char["values"]
    if len(values) < 2:
        return ""
    lo = min(values + [v for v in (char["lsl"],) if v is not None])
    hi = max(values + [v for v in (char["usl"],) if v is not None])
    if hi == lo:
        hi = lo + 1
    bins = 12
    width = (hi - lo) / bins
    counts = [0] * bins
    for v in values:
        counts[min(bins - 1, int((v - lo) / width))] += 1
    peak = max(counts) or 1
    W, H, pad = 640, 180, 30
    bars = ""
    for i, c in enumerate(counts):
        x = pad + i * (W - 2 * pad) / bins
        bw = (W - 2 * pad) / bins - 3
        bh = (H - 2 * pad) * c / peak
        bars += (f'<rect x="{x:.1f}" y="{H - pad - bh:.1f}" width="{bw:.1f}"'
                 f' height="{bh:.1f}" fill="#2563eb"/>')

    def x_of(v):
        return pad + (v - lo) / (hi - lo) * (W - 2 * pad)

    lines = ""
    for v, label in ((char["lsl"], "LSL"), (char["usl"], "USL")):
        if v is not None:
            lines += (f'<line x1="{x_of(v):.1f}" y1="8" x2="{x_of(v):.1f}"'
                      f' y2="{H - pad}" stroke="#dc2626" stroke-width="2"/>'
                      f'<text x="{x_of(v):.1f}" y="{H - 8}" font-size="11"'
                      f' fill="#dc2626" text-anchor="middle">{label} {v}</text>')
    mean = char["capability"]["mean"]
    if mean is not None:
        lines += (f'<line x1="{x_of(mean):.1f}" y1="8" x2="{x_of(mean):.1f}"'
                  f' y2="{H - pad}" stroke="#16a34a" stroke-dasharray="5,4"/>'
                  f'<text x="{x_of(mean):.1f}" y="{H - 8}" font-size="11"'
                  f' fill="#16a34a" text-anchor="middle">میانگین</text>')
    return (f'<svg viewBox="0 0 {W} {H}" style="width:100%;max-width:680px">'
            f'{bars}{lines}</svg>')


def capability_page(store, message="", error=""):
    note = (f'<p class="ok">{html.escape(message)}</p>' if message else
            f'<p class="err">{html.escape(error)}</p>' if error else "")
    sections = ""
    for char in store.list_characteristics():
        cap = char["capability"]

        def fmt(v, digits=3):
            return "—" if v is None else f"{v:.{digits}f}"

        sections += f"""
<section class="card"><h3>{html.escape(char["part_name"])} ـ
{html.escape(char["name"])} ({html.escape(char["unit"])})</h3>
<p>حدود مشخصه: LSL={fmt(char["lsl"])} · USL={fmt(char["usl"])} ·
هدف={fmt(char["target"])} · تعداد اندازه‌گیری: {cap["n"]}</p>
<p>میانگین: <strong>{fmt(cap["mean"])}</strong> ·
انحراف معیار: {fmt(cap["std"])} ·
Cp: <strong>{fmt(cap["cp"], 2)}</strong> ·
Cpk: <strong>{fmt(cap["cpk"], 2)}</strong> ·
خارج از مشخصه: {fmt(cap["out_of_spec_pct"], 1)}٪ ·
ارزیابی: <strong>{cap["verdict"]}</strong></p>
{_histogram_svg(char)}
<form method="post" action="/capability/measure"><div class="grid">
<input type="hidden" name="characteristic_id" value="{char["id"]}">
<label>مقادیر اندازه‌گیری (با فاصله یا ویرگول جدا کنید)
<input name="values" placeholder="مثل 2.51 2.49 2.52" required></label>
<label>اپراتور <input name="operator"></label>
</div><button type="submit">ثبت اندازه‌گیری‌ها</button></form></section>"""
    return _page("توانایی فرآیند", f"""
<section class="card"><h2>توانایی فرآیند (Cp/Cpk)</h2>{note}
<p style="color:#6b7280;font-size:13px">معیار رایج خودروسازی: Cpk حداقل
۱٫۳۳ قابل قبول و ۱٫۶۷ عالی است. برای نتیجه‌ی معتبر دست‌کم ۳۰ اندازه‌گیری
ثبت کنید.</p>
<form method="post" action="/capability"><div class="grid">
<label>نام قطعه <input name="part_name" required></label>
<label>مشخصه <input name="name" placeholder="مثل ضخامت دیواره" required></label>
<label>واحد <input name="unit" value="mm"></label>
<label>حد بالا USL <input name="usl" type="number" step="any"></label>
<label>حد پایین LSL <input name="lsl" type="number" step="any"></label>
<label>هدف <input name="target" type="number" step="any"></label>
</div><button type="submit">تعریف مشخصه</button></form></section>
{sections}""")


def users_page(store, current_user, message="", error=""):
    note = (f'<p class="ok">{html.escape(message)}</p>' if message else
            f'<p class="err">{html.escape(error)}</p>' if error else "")
    rows = ""
    for user in store.list_users():
        me = " (شما)" if user["id"] == current_user["id"] else ""
        active_fa = "فعال" if user["active"] else "غیرفعال"
        toggle = "غیرفعال‌کردن" if user["active"] else "فعال‌کردن"
        rows += f"""
<tr><td>{html.escape(user["username"])}{me}</td>
<td><form method="post" action="/users/role" style="display:flex;gap:6px">
<input type="hidden" name="user_id" value="{user["id"]}">
<select name="role">{_options(ROLE_FA, user["role"])}</select>
<button type="submit" style="margin:0;padding:6px 14px">ثبت نقش</button></form></td>
<td>{active_fa}</td>
<td><form method="post" action="/users/toggle">
<input type="hidden" name="user_id" value="{user["id"]}">
<button type="submit" style="margin:0;padding:6px 14px">{toggle}</button></form></td>
<td><form method="post" action="/users/password" style="display:flex;gap:6px">
<input type="hidden" name="user_id" value="{user["id"]}">
<input name="password" type="password" placeholder="رمز جدید" required>
<button type="submit" style="margin:0;padding:6px 14px">تغییر رمز</button></form></td></tr>"""
    return _page("مدیریت کاربران", f"""
<section class="card"><h2>مدیریت کاربران</h2>{note}
<table><thead><tr><th>نام کاربری</th><th>نقش</th><th>وضعیت</th>
<th>فعال/غیرفعال</th><th>بازنشانی رمز</th></tr></thead>
<tbody>{rows}</tbody></table>
<p style="color:#6b7280;font-size:13px">غیرفعال‌کردن کاربر یا تغییر رمز او،
نشست‌های فعالش را همان لحظه باطل می‌کند.</p></section>
<section class="card"><h2>کاربر جدید</h2>
<form method="post" action="/users"><div class="grid">
<label>نام کاربری <input name="username" required></label>
<label>رمز عبور (حداقل ۸ نویسه) <input name="password" type="password" required></label>
<label>نقش <select name="role">{_options(ROLE_FA, "inspector")}</select></label>
</div><button type="submit">ساختن کاربر</button></form></section>""")



def ai_page(store):
    facts = collect_facts(store)
    findings = expert_insights(facts)
    colors = {"critical": "#dc2626", "warning": "#d97706",
              "info": "#2563eb", "ok": "#16a34a"}
    labels = {"critical": "بحرانی", "warning": "هشدار",
              "info": "تحلیل", "ok": "مطلوب"}
    cards = "".join(
        f'<div style="background:#fff;border:1px solid #e2e8f0;'
        f'border-right:6px solid {colors[sev]};border-radius:10px;'
        f'padding:16px;margin:12px 0">'
        f'<strong style="color:{colors[sev]}">{labels[sev]}</strong> · '
        f'<strong>{html.escape(title)}</strong>'
        f'<p>{html.escape(detail)}</p>'
        f'<p><strong>اقدام پیشنهادی:</strong> {html.escape(action)}</p></div>'
        for sev, title, detail, action in findings)
    narrative = ""
    try:
        text = llm_narrative(facts)
    except Exception as exc:  # offline fallback keeps the page useful
        text = None
        narrative = (f'<p style="color:#b45309">تحلیل مدل زبانی در دسترس '
                     f'نبود ({html.escape(str(exc))})؛ تحلیل آفلاین زیر '
                     f'همچنان معتبر است.</p>')
    if text:
        narrative += (f'<div style="background:#eef6ff;border-radius:10px;'
                      f'padding:16px;white-space:pre-wrap">{html.escape(text)}'
                      f'</div>')
    else:
        narrative += ('<p style="color:#64748b">این تحلیل با موتور '
                      'کارشناسی آفلاین کیفیت‌پرو ساخته شده و به اینترنت '
                      'نیاز ندارد. برای تحلیل روایی با مدل زبانی، کلید '
                      'رایگان Groq یا OpenRouter را در متغیر '
                      'KEYFIATPRO_AI_API_KEY بگذارید.</p>')
    return _page("دستیار هوشمند کیفیت",
                "<h1>دستیار هوشمند کیفیت</h1>" + narrative + cards)

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):  # keep console clean
        pass

    def _lang(self):
        cookie = SimpleCookie(self.headers.get("Cookie", ""))
        morsel = cookie.get("lang")
        return morsel.value if morsel and morsel.value in ("fa", "en") else "fa"

    def _send(self, body, status=200, headers=None):
        body = translate_html(body, self._lang())
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(data)

    def _redirect(self, location, headers=None):
        self.send_response(303)
        self.send_header("Location", location)
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()

    def _session_token(self):
        cookie = SimpleCookie(self.headers.get("Cookie", ""))
        morsel = cookie.get("session")
        return morsel.value if morsel else None

    def _current_user(self, store):
        return store.user_for_session(self._session_token())

    def _require(self, store, permission):
        """Return the user, or None after sending login/403 response."""
        user = self._current_user(store)
        if user is None:
            self._redirect("/login")
            return None
        if not Store.can(user["role"], permission):
            self._send(_page("دسترسی ندارید",
                             "<p>نقش شما اجازه‌ی این کار را نمی‌دهد.</p>"),
                       403)
            return None
        return user

    def _form(self):
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length).decode("utf-8")
        return {k: v[0] for k, v in parse_qs(raw).items()}

    def do_GET(self):
        path = urlparse(self.path).path
        store = Store(DB_PATH)
        try:
            if path in ("/lang/en", "/lang/fa"):
                lang = path.rsplit("/", 1)[1]
                self._redirect("/", {
                    "Set-Cookie": f"lang={lang}; Path=/; SameSite=Lax; "
                                  "Max-Age=31536000"})
            elif path == "/login":
                self._send(login_page())
            elif path == "/logout":
                store.delete_session(self._session_token())
                self._redirect("/login", {
                    "Set-Cookie": "session=; Path=/; Max-Age=0; HttpOnly"})
            elif path == "/":
                if self._require(store, "view") is None:
                    return
                rows = store.inspection_rows()
                if not rows:
                    rows = load_inspection_log("inspection_log.csv")
                    store.import_csv_rows(rows)
                overall, line_rows, pareto_rows = build_report(rows)
                doc = render_dashboard(rows, overall, line_rows, pareto_rows)
                doc = doc.replace("<main>", NAV + "<main>", 1)
                self._send(doc)
            elif path == "/entry":
                if self._require(store, "entry") is None:
                    return
                self._send(entry_page())
            elif path == "/ncr":
                if self._require(store, "view") is None:
                    return
                self._send(ncr_page(store))
            elif path == "/ai":
                if self._require(store, "view") is None:
                    return
                self._send(ai_page(store))
            elif path == "/users":
                user = self._require(store, "admin")
                if user is None:
                    return
                self._send(users_page(store, user))
            elif path == "/capability":
                if self._require(store, "view") is None:
                    return
                self._send(capability_page(store))
            elif path == "/calibration":
                if self._require(store, "view") is None:
                    return
                self._send(calibration_page(store))
            elif path == "/audits":
                if self._require(store, "view") is None:
                    return
                self._send(audits_page(store))
            elif path.startswith("/ncr/") and path[5:].isdigit():
                if self._require(store, "view") is None:
                    return
                try:
                    self._send(ncr_detail_page(store, int(path[5:])))
                except ValueError:
                    self._send(_page("پیدا نشد",
                                     "<p>این عدم انطباق پیدا نشد.</p>"), 404)
            else:
                self._send(_page("پیدا نشد", "<p>صفحه پیدا نشد.</p>"), 404)
        finally:
            store.close()

    def do_POST(self):
        path = urlparse(self.path).path
        form = self._form()
        store = Store(DB_PATH)
        try:
            if path in ("/lang/en", "/lang/fa"):
                lang = path.rsplit("/", 1)[1]
                self._redirect("/", {
                    "Set-Cookie": f"lang={lang}; Path=/; SameSite=Lax; "
                                  "Max-Age=31536000"})
            elif path == "/login":
                user = store.authenticate(form.get("username", ""),
                                          form.get("password", ""))
                if user is None:
                    self._send(login_page("نام کاربری یا رمز عبور نادرست است."),
                               401)
                    return
                token = store.create_session(user["id"])
                self._redirect("/", {
                    "Set-Cookie": f"session={token}; Path=/; HttpOnly; "
                                  "SameSite=Lax; Max-Age=604800"})
            elif path == "/entry":
                if self._require(store, "entry") is None:
                    return
                try:
                    store.add_inspection(
                        form["date"], form["line"], form["part_name"],
                        int(form["total_inspected"]),
                        int(form["defective_parts"]), form["defect_type"],
                        form.get("shift", ""), form.get("operator", ""))
                    self._send(entry_page(message="رکورد بازرسی ثبت شد."))
                except (ValueError, KeyError) as exc:
                    self._send(entry_page(error=f"خطا: {exc}"), 400)
            elif path == "/ncr":
                if self._require(store, "ncr") is None:
                    return
                try:
                    ncr = store.create_ncr(
                        form["line"], form["part_name"], form["defect_type"],
                        int(form.get("quantity_affected") or 0),
                        form.get("severity", "major"),
                        form.get("description", ""), form.get("owner", ""),
                        form.get("due_date", ""))
                    self._send(ncr_page(
                        store, message=f'{ncr["number"]} ثبت شد.'))
                except (ValueError, KeyError) as exc:
                    self._send(ncr_page(store, error=f"خطا: {exc}"), 400)
            elif path.startswith("/ncr/"):
                if self._require(store, "ncr") is None:
                    return
                parts = path.strip("/").split("/")
                try:
                    ncr_id = int(parts[1])
                    if parts[2] == "status":
                        store.set_ncr_status(
                            ncr_id, form["status"],
                            root_cause=form.get("root_cause") or None,
                            disposition=form.get("disposition") or None)
                        msg = "وضعیت به‌روز شد."
                    elif parts[2] == "capa":
                        store.add_capa_action(
                            ncr_id, form["action"], form.get("owner", ""),
                            form.get("due_date", ""))
                        msg = "اقدام اصلاحی اضافه شد."
                    elif parts[2] == "capa-complete":
                        store.complete_capa_action(int(form["action_id"]))
                        msg = "اقدام اصلاحی انجام‌شده ثبت شد."
                    else:
                        raise ValueError("مسیر نامعتبر است.")
                    self._send(ncr_detail_page(store, ncr_id, message=msg))
                except (ValueError, KeyError, IndexError) as exc:
                    try:
                        page = ncr_detail_page(store, int(parts[1]),
                                               error=f"خطا: {exc}")
                    except Exception:
                        page = _page("خطا", f"<p>خطا: {html.escape(str(exc))}</p>")
                    self._send(page, 400)
            elif path in ("/capability", "/capability/measure"):
                if self._require(store, "entry") is None:
                    return
                try:
                    def num(key):
                        raw = (form.get(key) or "").strip()
                        return float(raw) if raw else None

                    if path == "/capability":
                        store.add_characteristic(
                            form["part_name"], form["name"],
                            form.get("unit", "mm"), num("usl"), num("lsl"),
                            num("target"))
                        msg = "مشخصه تعریف شد؛ حالا اندازه‌گیری‌ها را ثبت کنید."
                    else:
                        raw = form["values"].replace(",", " ").replace(
                            "،", " ")
                        values = [float(v) for v in raw.split()]
                        count = store.add_measurements(
                            int(form["characteristic_id"]), values,
                            operator=form.get("operator", ""))
                        msg = f"{count} اندازه‌گیری ثبت شد."
                    self._send(capability_page(store, message=msg))
                except (ValueError, KeyError) as exc:
                    self._send(capability_page(store, error=f"خطا: {exc}"),
                               400)
            elif path in ("/calibration", "/calibration/record"):
                if self._require(store, "ncr") is None:
                    return
                try:
                    if path == "/calibration":
                        store.add_instrument(
                            form["code"], form["name"],
                            form.get("location", ""),
                            int(form.get("interval_months") or 12),
                            form.get("last_calibrated", ""))
                        msg = f'تجهیز {form["code"]} ثبت شد.'
                    else:
                        store.record_calibration(
                            int(form["instrument_id"]), form["date"],
                            form.get("result", "pass"),
                            form.get("certificate", ""),
                            form.get("performed_by", ""))
                        msg = "کالیبراسیون ثبت و سررسید بعدی محاسبه شد."
                    self._send(calibration_page(store, message=msg))
                except (ValueError, KeyError) as exc:
                    self._send(calibration_page(store, error=f"خطا: {exc}"),
                               400)
            elif path in ("/audits", "/audits/status", "/audits/finding",
                          "/audits/finding-close"):
                if self._require(store, "ncr") is None:
                    return
                try:
                    if path == "/audits":
                        store.create_audit(
                            form["title"], form.get("standard", "ISO 9001"),
                            form.get("area", ""), form.get("auditor", ""),
                            form.get("planned_date", ""))
                        msg = "ممیزی برنامه‌ریزی شد."
                    elif path == "/audits/status":
                        store.set_audit_status(int(form["audit_id"]),
                                               form["status"])
                        msg = "وضعیت ممیزی به‌روز شد."
                    elif path == "/audits/finding":
                        store.add_audit_finding(
                            int(form["audit_id"]), form["finding"],
                            form.get("clause", ""),
                            form.get("severity", "minor"),
                            form.get("due_date", ""))
                        msg = "یافته‌ی ممیزی ثبت شد."
                    else:
                        store.close_audit_finding(int(form["finding_id"]))
                        msg = "یافته بسته شد."
                    self._send(audits_page(store, message=msg))
                except (ValueError, KeyError) as exc:
                    self._send(audits_page(store, error=f"خطا: {exc}"), 400)
            elif path in ("/users", "/users/role", "/users/toggle",
                          "/users/password"):
                user = self._require(store, "admin")
                if user is None:
                    return
                try:
                    if path == "/users":
                        store.create_user(form["username"], form["password"],
                                          form.get("role", "viewer"))
                        msg = f'کاربر {form["username"]} ساخته شد.'
                    else:
                        target_id = int(form["user_id"])
                        target = next((u for u in store.list_users()
                                       if u["id"] == target_id), None)
                        if target is None:
                            raise ValueError("کاربر پیدا نشد.")
                        last_admin = (target["role"] == "admin"
                                      and target["active"]
                                      and store.active_admin_count() <= 1)
                        if path == "/users/toggle":
                            if target_id == user["id"]:
                                raise ValueError(
                                    "نمی‌توانید خودتان را غیرفعال کنید.")
                            if last_admin and target["active"]:
                                raise ValueError(
                                    "آخرین مدیر سیستم را نمی‌توان غیرفعال کرد.")
                            store.set_user_active(target_id,
                                                  not target["active"])
                            msg = f'وضعیت {target["username"]} تغییر کرد.'
                        elif path == "/users/role":
                            if last_admin and form["role"] != "admin":
                                raise ValueError(
                                    "نقش آخرین مدیر سیستم را نمی‌توان کم کرد.")
                            store.set_user_role(target_id, form["role"])
                            msg = f'نقش {target["username"]} به‌روز شد.'
                        else:
                            store.set_user_password(target_id,
                                                    form["password"])
                            msg = f'رمز {target["username"]} تغییر کرد.'
                    self._send(users_page(store, user, message=msg))
                except (ValueError, KeyError) as exc:
                    self._send(users_page(store, user, error=f"خطا: {exc}"),
                               400)
            else:
                self._send(_page("پیدا نشد", "<p>صفحه پیدا نشد.</p>"), 404)
        finally:
            store.close()


def main(port=8765):
    if len(sys.argv) > 1 and sys.argv[1] == "create-user":
        # python3 server.py create-user USERNAME PASSWORD ROLE
        _, _, username, password, role = sys.argv
        store = Store(DB_PATH)
        try:
            store.create_user(username, password, role)
            print(f"User {username} created with role {role}")
        finally:
            store.close()
        return
    store = Store(DB_PATH)
    try:
        if store.user_count() == 0:
            password = os.environ.get("QUALITY_ADMIN_PASSWORD")
            if not password:
                print("No users yet. Create the first admin:\n"
                      "  python3 server.py create-user admin YOUR_PASSWORD admin\n"
                      "or set QUALITY_ADMIN_PASSWORD and restart.")
                return
            store.create_user("admin", password, "admin")
            print("Admin user 'admin' created from QUALITY_ADMIN_PASSWORD")
    finally:
        store.close()
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"Quality app running at http://localhost:{port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
