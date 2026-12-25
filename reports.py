"""Excel (.xlsx) and PDF quality reports, standard library only.

The workbook carries Persian sheet names and labels (Excel shapes the
text itself). The PDF is a clean one-page management summary; it uses
Latin labels because embedding a shaped Persian font would need external
dependencies, which this product deliberately avoids.
"""

from __future__ import annotations

import zipfile
from xml.sax.saxutils import escape as xml_escape

from dashboard import DEFECT_FA, LINE_FA

# ---------------------------------------------------------------- Excel

def _col_name(index):
    name = ""
    index += 1
    while index:
        index, rem = divmod(index - 1, 26)
        name = chr(65 + rem) + name
    return name


def _sheet_xml(rows):
    cells = []
    for r, row in enumerate(rows, start=1):
        rendered = []
        for c, value in enumerate(row):
            ref = f"{_col_name(c)}{r}"
            if isinstance(value, (int, float)):
                rendered.append(f'<c r="{ref}"><v>{value}</v></c>')
            else:
                rendered.append(
                    f'<c r="{ref}" t="inlineStr"><is><t>'
                    f'{xml_escape(str(value))}</t></is></c>')
        cells.append(f'<row r="{r}">{"".join(rendered)}</row>')
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<worksheet xmlns="http://schemas.openxmlformats.org/'
            'spreadsheetml/2006/main"><sheetViews><sheetView '
            'workbookViewId="0" rightToLeft="1"/></sheetViews>'
            f'<sheetData>{"".join(cells)}</sheetData></worksheet>')


def write_xlsx(path, sheets):
    """Write {sheet_name: [[cell, ...], ...]} as a real .xlsx workbook."""
    names = list(sheets)
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/'
        'content-types"><Default Extension="rels" ContentType="application/'
        'vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd'
        '.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        + "".join(
            f'<Override PartName="/xl/worksheets/sheet{i + 1}.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.'
            'spreadsheetml.worksheet+xml"/>'
            for i in range(len(names)))
        + "</Types>")
    rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/'
        '2006/relationships"><Relationship Id="rId1" Type="http://schemas.'
        'openxmlformats.org/officeDocument/2006/relationships/officeDocument"'
        ' Target="xl/workbook.xml"/></Relationships>')
    workbook_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/'
        '2006/relationships">'
        + "".join(
            f'<Relationship Id="rId{i + 1}" Type="http://schemas.'
            'openxmlformats.org/officeDocument/2006/relationships/worksheet"'
            f' Target="worksheets/sheet{i + 1}.xml"/>'
            for i in range(len(names)))
        + "</Relationships>")
    workbook = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/'
        'spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.'
        'org/officeDocument/2006/relationships"><sheets>'
        + "".join(
            f'<sheet name="{xml_escape(name)}" sheetId="{i + 1}" '
            f'r:id="rId{i + 1}"/>'
            for i, name in enumerate(names))
        + "</sheets></workbook>")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", rels)
        zf.writestr("xl/workbook.xml", workbook)
        zf.writestr("xl/_rels/workbook.xml.rels", workbook_rels)
        for i, name in enumerate(names):
            zf.writestr(f"xl/worksheets/sheet{i + 1}.xml",
                        _sheet_xml(sheets[name]))


def export_excel(path, rows, overall, line_rows, pareto_rows, ncrs=()):
    status_fa = {"OK": "مطلوب", "WARNING": "هشدار", "CRITICAL": "بحرانی"}
    summary = [
        ["شاخص", "مقدار"],
        ["PPM کلی", round(overall["ppm"])],
        ["DPMO", round(overall["dpmo"])],
        ["سطح سیگما", round(overall["sigma"], 2) if overall["sigma"] else ""],
        ["بازدهی عبور اول ٪", round(overall["fpy_pct"], 2)],
        ["نرخ عیب ٪", round(overall["defect_rate_pct"], 2)],
        ["بازرسی‌شده", overall["inspected"]],
        ["معیوب", overall["defective"]],
    ]
    lines = [["خط", "بازرسی‌شده", "معیوب", "نرخ عیب ٪", "PPM واقعی",
              "هدف PPM", "وضعیت"]]
    for r in line_rows:
        lines.append([LINE_FA.get(r["Line"], r["Line"]),
                      r["Total_Inspected"], r["Total_Defective"],
                      r["Defect_Rate_Pct"], r["Actual_PPM"], r["Target_PPM"],
                      status_fa[r["Status"]]])
    pareto_sheet = [["عیب", "تعداد", "سهم ٪", "سهم تجمعی ٪"]]
    for r in pareto_rows:
        pareto_sheet.append([DEFECT_FA.get(r["defect"], r["defect"]),
                             r["count"], round(r["share_pct"], 1),
                             round(r["cumulative_pct"], 1)])
    inspections = [["تاریخ", "خط", "قطعه", "بازرسی‌شده", "معیوب", "عیب"]]
    for r in rows:
        inspections.append([r["date"], LINE_FA.get(r["line"], r["line"]),
                            r["part_name"], r["inspected"], r["defective"],
                            DEFECT_FA.get(r["defect_type"], r["defect_type"])])
    sheets = {"خلاصه": summary, "خطوط تولید": lines, "پارتو": pareto_sheet,
              "رکوردهای بازرسی": inspections}
    if ncrs:
        ncr_sheet = [["شماره", "تاریخ", "خط", "قطعه", "عیب", "شدت",
                      "وضعیت", "مسئول", "سررسید"]]
        for n in ncrs:
            ncr_sheet.append([n["number"], n["date"],
                              LINE_FA.get(n["line"], n["line"]),
                              n["part_name"],
                              DEFECT_FA.get(n["defect_type"], n["defect_type"]),
                              n["severity"], n["status"], n["owner"],
                              n["due_date"]])
        sheets["عدم انطباق‌ها"] = ncr_sheet
    write_xlsx(path, sheets)


# ------------------------------------------------------------------ PDF

def _pdf_escape(text):
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


STATUS_FA = {"OK": "مطلوب", "WARNING": "هشدار", "CRITICAL": "بحرانی"}


def write_pdf_fa(path, overall, line_rows, pareto_rows, period=""):
    """One-page A4 management summary in Persian with embedded font."""
    from persian_pdf import PersianPDF

    pdf = PersianPDF()
    right = 547
    y = 792
    pdf.rect(0, 762, 595, 80, (0.12, 0.23, 0.54))
    pdf.commands.append("1 1 1 rg")
    pdf.text(right, y, "کیفیت‌پرو | گزارش تضمین و کنترل کیفیت", 18, bold=True)
    pdf.commands.append("0 0 0 rg")
    y = 736
    if period:
        pdf.text(right, y, period, 11)
        y -= 24
    pdf.text(right, y, "شاخص‌های کلیدی", 14, bold=True)
    y -= 24
    sigma = f"{overall['sigma']:.2f}" if overall["sigma"] else "-"
    for label, value in [
        ("PPM کلی", f"{overall['ppm']:,.0f}"),
        ("DPMO", f"{overall['dpmo']:,.0f}"),
        ("سطح سیگما", sigma),
        ("بازده عبور اول FPY", f"{overall['fpy_pct']:.2f}%"),
        ("نرخ عیب", f"{overall['defect_rate_pct']:.2f}%"),
        ("بازرسی‌شده / معیوب",
         f"{overall['inspected']:,} / {overall['defective']:,}"),
    ]:
        pdf.text(right, y, label, 11)
        pdf.text(300, y, value, 11, bold=True, align="left")
        y -= 20
    y -= 10
    pdf.text(right, y, "عملکرد خطوط تولید (PPM در برابر هدف)", 14, bold=True)
    y -= 24
    for r in line_rows:
        name = LINE_FA.get(r["Line"], r["Line"])
        pdf.text(right, y, name, 11)
        pdf.text(300, y,
                 f"{r['Actual_PPM']:,} / {r['Target_PPM']:,}  "
                 f"{STATUS_FA.get(r['Status'], r['Status'])}",
                 11, align="left")
        y -= 20
    y -= 10
    pdf.text(right, y, "تحلیل پارتوی عیب‌ها", 14, bold=True)
    y -= 24
    for r in pareto_rows:
        name = DEFECT_FA.get(r["defect"], r["defect"])
        pdf.text(right, y, name, 11)
        pdf.text(300, y,
                 f"{r['count']}  {r['share_pct']:.1f}%  "
                 f"تجمعی {r['cumulative_pct']:.1f}%",
                 11, align="left")
        y -= 20
    pdf.save(path)


def write_pdf(path, overall, line_rows, pareto_rows, period=""):
    """One-page A4 management summary; Persian when the font is bundled."""
    try:
        write_pdf_fa(path, overall, line_rows, pareto_rows, period)
        return
    except (OSError, KeyError, struct_error()):
        pass
    _write_pdf_latin(path, overall, line_rows, pareto_rows, period)


def struct_error():
    import struct
    return struct.error


def _write_pdf_latin(path, overall, line_rows, pareto_rows, period=""):
    lines = []
    y = 800

    def text(x, value, size=11, bold=False):
        nonlocal y
        font = "F2" if bold else "F1"
        lines.append(f"BT /{font} {size} Tf {x} {y} Td "
                     f"({_pdf_escape(value)}) Tj ET")
        y -= size + 7

    text(48, "Industrial Quality Report", 18, bold=True)
    if period:
        text(48, period, 11)
    y -= 6
    text(48, "Overall KPIs", 13, bold=True)
    sigma = f"{overall['sigma']:.2f}" if overall["sigma"] else "-"
    for label, value in [
        ("Overall PPM", f"{overall['ppm']:,.0f}"),
        ("DPMO", f"{overall['dpmo']:,.0f}"),
        ("Sigma level", sigma),
        ("First pass yield", f"{overall['fpy_pct']:.2f}%"),
        ("Defect rate", f"{overall['defect_rate_pct']:.2f}%"),
        ("Inspected / defective",
         f"{overall['inspected']:,} / {overall['defective']:,}"),
    ]:
        text(64, f"{label}: {value}")
    y -= 6
    text(48, "Line performance (PPM vs target)", 13, bold=True)
    for r in line_rows:
        text(64, f"{r['Line']:<16} actual {r['Actual_PPM']:>7,}  "
                 f"target {r['Target_PPM']:>7,}  {r['Status']}")
    y -= 6
    text(48, "Pareto of defects", 13, bold=True)
    for r in pareto_rows:
        text(64, f"{r['defect']:<18} count {r['count']:<4} "
                 f"share {r['share_pct']:.1f}%  "
                 f"cumulative {r['cumulative_pct']:.1f}%")

    content = "\n".join(lines).encode("latin-1", "replace")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        (b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
         b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R /F2 6 0 R >> >> >>"),
        b"<< /Length " + str(len(content)).encode() + b" >>\nstream\n"
        + content + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + obj + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n".encode()
    out += b"0000000000 65535 f \n"
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode()
    out += (f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref}\n%%EOF\n").encode()
    with open(path, "wb") as fh:
        fh.write(out)
