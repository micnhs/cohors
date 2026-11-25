"""Deterministic statistics for risk assessment and trend reporting (no external deps, reproducible).

* exact Poisson test (one-sided, upper tail) of observed events vs. baseline rate x exposure
* incidence rate per 1000 implants with exact (Garwood) 95 % CI
* Poisson CUSUM on standardised quarterly residuals
* PMS-plan indicator evaluation (THRESHOLD | POISSON | CUSUM)
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field

STATS_VERSION = "stats-1.0.0"


def poisson_pmf(k: int, lam: float) -> float:
    if lam <= 0:
        return 1.0 if k == 0 else 0.0
    return math.exp(k * math.log(lam) - lam - math.lgamma(k + 1))


def poisson_sf(k: int, lam: float) -> float:
    """P(X >= k), X ~ Poisson(lam)."""
    if k <= 0:
        return 1.0
    if lam <= 0:
        return 0.0
    return max(0.0, min(1.0, 1.0 - sum(poisson_pmf(i, lam) for i in range(k))))


def _gammainc_lower_reg(a: float, x: float) -> float:
    """Regularised lower incomplete gamma P(a, x) (Numerical Recipes series / continued fraction)."""
    if x <= 0:
        return 0.0
    gln = math.lgamma(a)
    if x < a + 1:
        ap, s, d = a, 1.0 / a, 1.0 / a
        for _ in range(1000):
            ap += 1
            d *= x / ap
            s += d
            if abs(d) < abs(s) * 1e-15:
                break
        return s * math.exp(-x + a * math.log(x) - gln)
    b = x + 1 - a
    c = 1 / 1e-300
    d = 1 / b
    h = d
    for i in range(1, 1000):
        an = -i * (i - a)
        b += 2
        d = an * d + b
        d = 1e-300 if abs(d) < 1e-300 else d
        c = b + an / c
        c = 1e-300 if abs(c) < 1e-300 else c
        d = 1 / d
        delta = d * c
        h *= delta
        if abs(delta - 1) < 1e-15:
            break
    return 1 - math.exp(-x + a * math.log(x) - gln) * h


def gamma_ppf(q: float, a: float) -> float:
    lo, hi = 0.0, max(10.0, a * 10 + 50)
    for _ in range(200):
        mid = (lo + hi) / 2
        if _gammainc_lower_reg(a, mid) < q:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def poisson_ci(k: int, conf: float = 0.95) -> tuple[float, float]:
    """Exact (Garwood) CI for a Poisson count."""
    alpha = 1 - conf
    lower = 0.0 if k == 0 else gamma_ppf(alpha / 2, k)
    upper = gamma_ppf(1 - alpha / 2, k + 1)
    return lower, upper


def rate_per_1000(events: int, exposure: int, conf: float = 0.95) -> dict:
    if exposure <= 0:
        return {"events": events, "exposure": exposure, "rate_per_1000": None, "ci_low": None, "ci_high": None}
    lo, hi = poisson_ci(events, conf)
    return {
        "events": events,
        "exposure": exposure,
        "rate_per_1000": round(events / exposure * 1000, 4),
        "ci_low": round(lo / exposure * 1000, 4),
        "ci_high": round(hi / exposure * 1000, 4),
        "confidence": conf,
    }


def poisson_exact_test(observed: int, exposure: int, baseline_rate_per_1000: float) -> dict:
    expected = baseline_rate_per_1000 * exposure / 1000
    p = poisson_sf(observed, expected)
    return {
        "observed": observed,
        "expected": round(expected, 4),
        "ratio_observed_expected": round(observed / expected, 3) if expected > 0 else None,
        "p_value": round(p, 6),
        "method": "poisson_exact_one_sided",
    }


def cusum(observed: list[int], expected: list[float], k: float = 0.5, h: float = 4.0) -> dict:
    """Upper CUSUM on standardised residuals z_t = (o_t - e_t)/sqrt(e_t)."""
    s, path, alarm_at = 0.0, [], None
    for i, (o, e) in enumerate(zip(observed, expected)):
        z = (o - e) / math.sqrt(e) if e > 0 else (float(o) if o else 0.0)
        s = max(0.0, s + z - k)
        path.append(round(s, 4))
        if alarm_at is None and s > h:
            alarm_at = i
    return {"method": "cusum", "k": k, "h": h, "path": path, "max": max(path) if path else 0.0,
            "alarm": alarm_at is not None, "alarm_index": alarm_at}


@dataclass
class IndicatorResult:
    indicator: str
    method: str
    current_events: int
    current_exposure: int
    current_rate_per_1000: float | None
    ci_low: float | None
    ci_high: float | None
    baseline_rate_per_1000: float | None
    baseline_events: int
    baseline_exposure: int
    threshold: float
    p_value: float | None
    expected: float | None
    breach: bool
    cusum: dict | None = None
    series: list[dict] = field(default_factory=list)
    stats_version: str = STATS_VERSION

    def as_dict(self) -> dict:
        return asdict(self)


def evaluate_indicator(
    indicator: str,
    method: str,
    threshold: float,
    series: list[dict],
    alpha: float = 0.05,
) -> IndicatorResult:
    """``series``: chronological list of {"period": "2026-Q3", "events": int, "exposure": int}; last = current."""
    if not series:
        raise ValueError("empty series")
    *base, cur = series
    b_events = sum(p["events"] for p in base)
    b_expo = sum(p["exposure"] for p in base)
    baseline = (b_events / b_expo * 1000) if b_expo else None
    rate = rate_per_1000(cur["events"], cur["exposure"])
    test = poisson_exact_test(cur["events"], cur["exposure"], baseline) if baseline is not None and baseline > 0 else None
    cus = None
    method = method.upper()
    if method == "THRESHOLD":
        breach = rate["rate_per_1000"] is not None and rate["rate_per_1000"] > threshold
    elif method == "POISSON":
        breach = bool(test and test["p_value"] < (threshold if threshold < 1 else alpha))
    elif method == "CUSUM":
        base_rate = baseline or 0.0
        cus = cusum([p["events"] for p in series], [base_rate * p["exposure"] / 1000 for p in series], h=threshold or 4.0)
        breach = bool(cus["alarm"] and cus["alarm_index"] == len(series) - 1) or (cus["path"][-1] > (threshold or 4.0))
    else:
        raise ValueError(f"unknown method {method}")
    return IndicatorResult(
        indicator=indicator,
        method=method,
        current_events=cur["events"],
        current_exposure=cur["exposure"],
        current_rate_per_1000=rate["rate_per_1000"],
        ci_low=rate["ci_low"],
        ci_high=rate["ci_high"],
        baseline_rate_per_1000=round(baseline, 4) if baseline is not None else None,
        baseline_events=b_events,
        baseline_exposure=b_expo,
        threshold=threshold,
        p_value=test["p_value"] if test else None,
        expected=test["expected"] if test else None,
        breach=breach,
        cusum=cus,
        series=[{**p, "rate_per_1000": round(p["events"] / p["exposure"] * 1000, 4) if p["exposure"] else None} for p in series],
    )


def quarter_of(d) -> str:
    return f"{d.year}-Q{(d.month - 1) // 3 + 1}"


def quarter_bounds(label: str):
    from datetime import date

    year, q = int(label[:4]), int(label[-1])
    start = date(year, 3 * (q - 1) + 1, 1)
    end = date(year + 1, 1, 1) if q == 4 else date(year, 3 * q + 1, 1)
    return start, end


def previous_quarters(label: str, n: int) -> list[str]:
    year, q = int(label[:4]), int(label[-1])
    out = []
    for _ in range(n):
        q -= 1
        if q == 0:
            year, q = year - 1, 4
        out.append(f"{year}-Q{q}")
    return list(reversed(out))
