"""Core quality metrics for industrial QA/QC.

Pure, tested calculations used by the reporting layer. Every function
validates its inputs and raises ValueError on impossible data, because a
sellable quality product must never silently produce a wrong number.
"""

from __future__ import annotations

import math
from statistics import NormalDist
from typing import Iterable, Mapping

_NORM = NormalDist()


def _validate_counts(defective: float, inspected: float) -> None:
    if inspected <= 0:
        raise ValueError("inspected must be greater than zero")
    if defective < 0:
        raise ValueError("defective must not be negative")
    if defective > inspected:
        raise ValueError("defective cannot exceed inspected")


def defect_rate_pct(defective: float, inspected: float) -> float:
    """Percentage of inspected units that are defective."""
    _validate_counts(defective, inspected)
    return (defective / inspected) * 100.0


def ppm(defective: float, inspected: float) -> float:
    """Defective parts per million inspected units."""
    _validate_counts(defective, inspected)
    return (defective / inspected) * 1_000_000.0


def dpmo(defects: float, units: float, opportunities_per_unit: float = 1) -> float:
    """Defects per million opportunities.

    `defects` is the total number of defects (a unit may carry several),
    `opportunities_per_unit` is how many chances for a defect each unit has.
    """
    if units <= 0:
        raise ValueError("units must be greater than zero")
    if opportunities_per_unit <= 0:
        raise ValueError("opportunities_per_unit must be greater than zero")
    if defects < 0:
        raise ValueError("defects must not be negative")
    if defects > units * opportunities_per_unit:
        raise ValueError("defects cannot exceed total opportunities")
    return (defects / (units * opportunities_per_unit)) * 1_000_000.0


def sigma_level(dpmo_value: float, shift: float = 1.5) -> float:
    """Process sigma level for a DPMO value.

    Uses the conventional long-term 1.5 sigma shift by default, so
    3.4 DPMO maps to 6 sigma. Pass shift=0 for the short-term value.
    """
    if dpmo_value <= 0:
        raise ValueError("dpmo must be greater than zero to compute sigma")
    if dpmo_value >= 1_000_000:
        raise ValueError("dpmo must be below 1,000,000 to compute sigma")
    yield_rate = 1.0 - dpmo_value / 1_000_000.0
    return _NORM.inv_cdf(yield_rate) + shift


def first_pass_yield(defective: float, inspected: float) -> float:
    """Fraction of units passing without rework (0..1)."""
    _validate_counts(defective, inspected)
    return 1.0 - defective / inspected


def rolled_throughput_yield(step_yields: Iterable[float]) -> float:
    """Product of first-pass yields across process steps (0..1)."""
    result = 1.0
    count = 0
    for y in step_yields:
        if not 0.0 <= y <= 1.0:
            raise ValueError("each step yield must be between 0 and 1")
        result *= y
        count += 1
    if count == 0:
        raise ValueError("at least one step yield is required")
    return result


def process_capability(
    mean: float,
    std_dev: float,
    usl: float | None = None,
    lsl: float | None = None,
) -> dict[str, float | None]:
    """Cp/Cpk (or Pp/Ppk with overall std) for a measured characteristic.

    Pass within-subgroup sigma for Cp/Cpk and overall sigma for Pp/Ppk;
    the maths is identical. One-sided specs return cp=None.
    """
    if std_dev <= 0:
        raise ValueError("std_dev must be greater than zero")
    if usl is None and lsl is None:
        raise ValueError("at least one specification limit is required")
    if usl is not None and lsl is not None and usl <= lsl:
        raise ValueError("usl must be greater than lsl")

    cpu = (usl - mean) / (3.0 * std_dev) if usl is not None else None
    cpl = (mean - lsl) / (3.0 * std_dev) if lsl is not None else None
    cp = (usl - lsl) / (6.0 * std_dev) if (usl is not None and lsl is not None) else None
    sides = [v for v in (cpu, cpl) if v is not None]
    return {"cp": cp, "cpk": min(sides), "cpu": cpu, "cpl": cpl}


def p_chart_limits(
    total_defective: float, total_inspected: float, sample_size: float
) -> dict[str, float]:
    """Center line and 3-sigma control limits for a p-chart subgroup."""
    _validate_counts(total_defective, total_inspected)
    if sample_size <= 0:
        raise ValueError("sample_size must be greater than zero")
    p_bar = total_defective / total_inspected
    sigma_p = math.sqrt(p_bar * (1.0 - p_bar) / sample_size)
    return {
        "center": p_bar,
        "ucl": min(1.0, p_bar + 3.0 * sigma_p),
        "lcl": max(0.0, p_bar - 3.0 * sigma_p),
    }


def pareto(defect_counts: Mapping[str, float]) -> list[dict[str, float | str]]:
    """Pareto rows sorted by count desc with share and cumulative share %."""
    total = sum(defect_counts.values())
    if total <= 0:
        raise ValueError("total defect count must be greater than zero")
    rows: list[dict[str, float | str]] = []
    cumulative = 0.0
    for defect, count in sorted(defect_counts.items(), key=lambda kv: kv[1], reverse=True):
        if count < 0:
            raise ValueError("defect counts must not be negative")
        share = (count / total) * 100.0
        cumulative += share
        rows.append(
            {
                "defect": defect,
                "count": count,
                "share_pct": share,
                "cumulative_pct": cumulative,
            }
        )
    return rows


def ppm_status(actual_ppm: float, target_ppm: float) -> str:
    """OK at/under target, WARNING within +25%, otherwise CRITICAL."""
    if target_ppm <= 0:
        raise ValueError("target_ppm must be greater than zero")
    if actual_ppm < 0:
        raise ValueError("actual_ppm must not be negative")
    if actual_ppm <= target_ppm:
        return "OK"
    if actual_ppm <= target_ppm * 1.25:
        return "WARNING"
    return "CRITICAL"
