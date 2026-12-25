"""Statistical process control: p-charts with out-of-control rules.

Builds per-line p-chart series from inspection subgroups (one subgroup per
line per date), computes variable control limits for each subgroup size,
and flags Western Electric / Nelson-style rule violations.
"""

from __future__ import annotations

import math
from collections import defaultdict


def build_subgroups(rows):
    """Aggregate inspection rows into (line, date) subgroups, sorted by date."""
    groups = defaultdict(lambda: {"inspected": 0, "defective": 0})
    for r in rows:
        g = groups[(r["line"], r["date"])]
        g["inspected"] += r["inspected"]
        g["defective"] += r["defective"]

    by_line = defaultdict(list)
    for (line, date), g in sorted(groups.items()):
        by_line[line].append({
            "date": date,
            "inspected": g["inspected"],
            "defective": g["defective"],
        })
    return dict(by_line)


def p_chart(subgroups):
    """Return p-chart points with center line, sigma and control limits.

    Each point: date, inspected, defective, p, center, sigma, ucl, lcl,
    zone boundaries at 1/2/3 sigma, and rule violations (list of codes).
    """
    total_inspected = sum(s["inspected"] for s in subgroups)
    total_defective = sum(s["defective"] for s in subgroups)
    if total_inspected <= 0:
        raise ValueError("total inspected must be greater than zero")
    p_bar = total_defective / total_inspected

    points = []
    for s in subgroups:
        n = s["inspected"]
        if n <= 0:
            raise ValueError("subgroup inspected must be greater than zero")
        sigma = math.sqrt(p_bar * (1.0 - p_bar) / n)
        points.append({
            "date": s["date"],
            "inspected": n,
            "defective": s["defective"],
            "p": s["defective"] / n,
            "center": p_bar,
            "sigma": sigma,
            "ucl": min(1.0, p_bar + 3 * sigma),
            "lcl": max(0.0, p_bar - 3 * sigma),
            "violations": [],
        })

    _apply_rules(points)
    return points


def _z(point):
    """Distance from center line in sigma units (0 when sigma is 0)."""
    if point["sigma"] == 0:
        return 0.0
    return (point["p"] - point["center"]) / point["sigma"]


def _apply_rules(points):
    zs = [_z(p) for p in points]
    for i, point in enumerate(points):
        # Rule 1: one point beyond 3 sigma.
        if abs(zs[i]) > 3:
            point["violations"].append("R1_BEYOND_3SIGMA")
        # Rule 2: 2 of 3 consecutive points beyond 2 sigma, same side.
        if i >= 2:
            window = zs[i - 2:i + 1]
            if sum(1 for z in window if z > 2) >= 2 or \
               sum(1 for z in window if z < -2) >= 2:
                point["violations"].append("R2_2OF3_BEYOND_2SIGMA")
        # Rule 3: 4 of 5 consecutive points beyond 1 sigma, same side.
        if i >= 4:
            window = zs[i - 4:i + 1]
            if sum(1 for z in window if z > 1) >= 4 or \
               sum(1 for z in window if z < -1) >= 4:
                point["violations"].append("R3_4OF5_BEYOND_1SIGMA")
        # Rule 4: 8 consecutive points on the same side of the center line.
        if i >= 7:
            window = zs[i - 7:i + 1]
            if all(z > 0 for z in window) or all(z < 0 for z in window):
                point["violations"].append("R4_8_SAME_SIDE")
        # Rule 5: 6 consecutive points steadily increasing or decreasing.
        if i >= 5:
            ps = [points[j]["p"] for j in range(i - 5, i + 1)]
            if all(ps[j] < ps[j + 1] for j in range(5)) or \
               all(ps[j] > ps[j + 1] for j in range(5)):
                point["violations"].append("R5_TREND_6")


def summarize(points):
    """One-line process state for a p-chart series."""
    flagged = [p for p in points if p["violations"]]
    return {
        "subgroups": len(points),
        "center_ppm": points[0]["center"] * 1_000_000 if points else 0.0,
        "out_of_control_points": len(flagged),
        "in_control": len(flagged) == 0,
    }
