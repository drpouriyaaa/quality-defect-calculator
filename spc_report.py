"""Render per-line p-charts as a self-contained HTML report (inline SVG)."""

from __future__ import annotations

import html

from spc import build_subgroups, p_chart, summarize

W, H = 760, 300
PAD_L, PAD_R, PAD_T, PAD_B = 64, 16, 28, 42


def _svg_chart(line, points):
    values = [p["p"] for p in points] + [p["ucl"] for p in points] + \
             [p["lcl"] for p in points] + [points[0]["center"]]
    y_max = max(values) * 1.15 or 0.01
    plot_w = W - PAD_L - PAD_R
    plot_h = H - PAD_T - PAD_B

    def x(i):
        if len(points) == 1:
            return PAD_L + plot_w / 2
        return PAD_L + plot_w * i / (len(points) - 1)

    def y(v):
        return PAD_T + plot_h * (1 - v / y_max)

    def poly(key, color, dash=""):
        pts = " ".join(f"{x(i):.1f},{y(p[key]):.1f}" for i, p in enumerate(points))
        return (f'<polyline points="{pts}" fill="none" stroke="{color}" '
                f'stroke-width="1.5" {dash}/>')

    parts = [
        f'<svg viewBox="0 0 {W} {H}" width="100%" role="img" '
        f'aria-label="p-chart {html.escape(line)}">',
        f'<text x="{PAD_L}" y="18" font-size="15" font-weight="600">'
        f'{html.escape(line)} — p-chart</text>',
    ]
    # y gridlines at 0, center, ucl-ish max
    for v in (0.0, points[0]["center"], y_max / 1.15):
        parts.append(
            f'<line x1="{PAD_L}" y1="{y(v):.1f}" x2="{W - PAD_R}" '
            f'y2="{y(v):.1f}" stroke="#e5e7eb"/>'
            f'<text x="{PAD_L - 6}" y="{y(v) + 4:.1f}" font-size="11" '
            f'text-anchor="end" fill="#6b7280">{v * 100:.1f}%</text>'
        )
    parts.append(poly("ucl", "#dc2626", 'stroke-dasharray="5 4"'))
    parts.append(poly("lcl", "#dc2626", 'stroke-dasharray="5 4"'))
    center_y = y(points[0]["center"])
    parts.append(
        f'<line x1="{PAD_L}" y1="{center_y:.1f}" x2="{W - PAD_R}" '
        f'y2="{center_y:.1f}" stroke="#2563eb" stroke-width="1.5"/>'
    )
    parts.append(poly("p", "#111827"))
    for i, p in enumerate(points):
        bad = bool(p["violations"])
        color = "#dc2626" if bad else "#111827"
        title = (f'{p["date"]}: {p["defective"]}/{p["inspected"]} '
                 f'= {p["p"] * 100:.2f}%'
                 + (f' [{", ".join(p["violations"])}]' if bad else ""))
        parts.append(
            f'<circle cx="{x(i):.1f}" cy="{y(p["p"]):.1f}" r="4.5" '
            f'fill="{color}"><title>{html.escape(title)}</title></circle>'
            f'<text x="{x(i):.1f}" y="{H - PAD_B + 16}" font-size="10" '
            f'text-anchor="middle" fill="#6b7280">{html.escape(p["date"][5:])}</text>'
        )
    parts.append(
        f'<text x="{W - PAD_R}" y="18" font-size="11" text-anchor="end" '
        f'fill="#6b7280">center {points[0]["center"] * 100:.2f}% · '
        f'red dashed = control limits</text></svg>'
    )
    return "".join(parts)


def render_spc_html(rows):
    """Full HTML document with one p-chart per production line."""
    sections = []
    for line, subgroups in sorted(build_subgroups(rows).items()):
        points = p_chart(subgroups)
        summary = summarize(points)
        state = ("In control" if summary["in_control"] else
                 f'{summary["out_of_control_points"]} out-of-control point(s)')
        sections.append(
            f'<section><h2>{html.escape(line)}</h2>'
            f'<p>{summary["subgroups"]} subgroup(s) · center '
            f'{summary["center_ppm"]:,.0f} PPM · <strong>{state}</strong></p>'
            f'{_svg_chart(line, points)}</section>'
        )
    return (
        "<!DOCTYPE html><html lang=\"en\"><head><meta charset=\"utf-8\">"
        "<title>SPC p-charts</title><style>"
        "body{font-family:system-ui,sans-serif;margin:24px;color:#111827}"
        "section{border:1px solid #e5e7eb;border-radius:12px;"
        "padding:16px;margin-bottom:20px}h2{margin:0 0 4px}p{margin:0 0 8px;"
        "color:#374151}</style></head><body>"
        "<h1>Statistical Process Control — p-charts</h1>"
        + "".join(sections) + "</body></html>"
    )
