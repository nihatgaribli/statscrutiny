"""Effect sizes from 2 x 2 tables: odds ratio, risk ratio, risk difference.

Layout (rows = groups, columns = outcome):

                 event   no event
    group 1        a        b
    group 2        c        d

    OR = (a d) / (b c)
    RR = [a / (a + b)] / [c / (c + d)]
    RD = a / (a + b) - c / (c + d)          (a proportion; percent=True for points)

Point estimate: computed exactly (fractions) and compared with the printed
interval (rounding or truncation; rounding.py). When a cell is zero the
Haldane-Anscombe correction (0.5 added to every cell) is also accepted. If the
printed value matches only with the groups or the outcome swapped (e.g. 1/OR),
the result is UNRESOLVED: the article may define the reference differently.
Otherwise INCONSISTENT. Adjusted estimates (regression, stratified,
Mantel-Haenszel) are UNASSESSABLE.

Confidence interval (optional): compared with the large-sample interval, Woolf's
log interval for OR, the Katz log interval for RR, the Wald interval for RD.
Many other methods exist (exact, Cornfield, mid-p, Miettinen-Nurminen, Newcombe,
Wilson), so a CI that does not match is UNRESOLVED unless the caller declares
the method (`ci_method='woolf'`, 'katz' or 'wald'), in which case it is
INCONSISTENT.

References: Woolf B. On estimating the relation between blood group and disease.
Ann Hum Genet 1955;19:251-3. Katz D, Baptista J, Azen SP, Pike MC. Obtaining
confidence intervals for the risk ratio in cohort studies. Biometrics
1978;34:469-74.
"""

from __future__ import annotations

import math
from fractions import Fraction

from scipy import stats

from .result import CheckResult, Status, unassessable
from .rounding import exact_int, parse_printed, printed_interval

CHECK = "2x2"
MEASURES = ("OR", "RR", "RD")
_DEFAULT_CI = {"OR": "woolf", "RR": "katz", "RD": "wald"}
_ORDER = {Status.INCONSISTENT: 3, Status.UNRESOLVED: 2, Status.CONSISTENT: 1, Status.UNASSESSABLE: 0}


def _measure(m: str, a, b, c, d) -> Fraction | None:
    n1, n2 = a + b, c + d
    if n1 == 0 or n2 == 0:
        return None
    if m == "OR":
        return None if b * c == 0 else Fraction(a * d) / Fraction(b * c)
    if m == "RR":
        return None if c == 0 else (Fraction(a) / n1) / (Fraction(c) / n2)
    return Fraction(a, 1) / n1 - Fraction(c, 1) / n2


def _ci(m: str, a, b, c, d, z: float) -> tuple[float, float] | None:
    a, b, c, d = map(float, (a, b, c, d))
    n1, n2 = a + b, c + d
    try:
        if m == "OR":
            if min(a, b, c, d) <= 0:
                return None
            lo = math.log(a * d / (b * c))
            se = math.sqrt(1 / a + 1 / b + 1 / c + 1 / d)
            return math.exp(lo - z * se), math.exp(lo + z * se)
        if m == "RR":
            if a <= 0 or c <= 0:
                return None
            lr = math.log((a / n1) / (c / n2))
            se = math.sqrt(1 / a - 1 / n1 + 1 / c - 1 / n2)
            return math.exp(lr - z * se), math.exp(lr + z * se)
        p1, p2 = a / n1, c / n2
        se = math.sqrt(p1 * (1 - p1) / n1 + p2 * (1 - p2) / n2)
        return p1 - p2 - z * se, p1 - p2 + z * se
    except (ZeroDivisionError, ValueError):
        return None


def _orientations(a, b, c, d) -> list[tuple[str, tuple]]:
    """Cell layouts to try: as given, then groups swapped, outcome swapped, both."""
    return [("as given", (a, b, c, d)), ("groups swapped", (c, d, a, b)),
            ("outcome swapped", (b, a, d, c)), ("groups and outcome swapped", (d, c, b, a))]


def _variants(cells: tuple) -> list[tuple[bool, tuple]]:
    """The table itself and, if a cell is zero, the Haldane-Anscombe corrected table."""
    out = [(False, cells)]
    if 0 in cells:
        out.append((True, tuple(Fraction(x) + Fraction(1, 2) for x in cells)))
    return out


def check_2x2(a, b, c, d, measure: str, estimate: str, lower: str | None = None, upper: str | None = None,
              level: str = "95", ci_method: str | None = None, percent: bool = False,
              adjusted: bool = False) -> CheckResult:
    """Check a reported OR, RR or RD (and optionally its CI) against the 2 x 2 table it comes from.

    Args:
        a, b, c, d: cell counts (group 1 events, group 1 non-events, group 2 events,
            group 2 non-events), as int or digit strings.
        measure: 'OR', 'RR' or 'RD'.
        estimate: printed estimate, as a string.
        lower, upper: printed CI limits (optional; both or neither).
        level: confidence level in percent.
        ci_method: 'woolf' (OR), 'katz' (RR) or 'wald' (RD) if the article states
            it; None when unstated (a CI mismatch is then UNRESOLVED).
        percent: RD printed in percentage points.
        adjusted: adjusted or model-based estimate -> UNASSESSABLE.
    """
    m = str(measure).upper()
    if m not in MEASURES:
        return unassessable(CHECK, f"unknown measure {measure!r}")
    if adjusted:
        return unassessable(CHECK, "adjusted or model-based estimate")
    if (lower is None) != (upper is None):
        return unassessable(CHECK, "give both CI limits or neither")
    if ci_method is not None and ci_method.lower() != _DEFAULT_CI[m]:
        return unassessable(CHECK, f"CI method {ci_method!r} is not implemented for {m}")
    try:
        cells = tuple(exact_int(x) for x in (a, b, c, d))
        est_iv = printed_interval(estimate)
        lv = float(parse_printed(level).value)
        if not 0 < lv < 100:
            raise ValueError("level must be between 0 and 100")
        ci_ivs = (printed_interval(lower), printed_interval(upper)) if lower is not None else None
    except (ValueError, TypeError) as e:
        return unassessable(CHECK, f"invalid input: {e}")
    if cells[0] + cells[1] == 0 or cells[2] + cells[3] == 0:
        return unassessable(CHECK, "a group has no participants")
    z = float(stats.norm.ppf(1 - (1 - lv / 100) / 2))
    k = 100 if (m == "RD" and percent) else 1

    details: dict = {"measure": m, "cells": list(cells)}
    matches = []          # (orientation, corrected, cells used)
    computed = {}
    for name, cs in _orientations(*cells):
        for corrected, cc in _variants(cs):
            val = _measure(m, *cc)
            if val is None:
                continue
            computed.setdefault(name, []).append(float(val * k))
            if est_iv.contains(val * k):
                matches.append((name, corrected, cc))
    details["computed"] = computed
    if not computed:
        return unassessable(CHECK, f"{m} undefined for this table", **details)

    exact = [x for x in matches if x[0] == "as given"]
    if exact:
        est_part = CheckResult(CHECK, Status.CONSISTENT, f"{m} matches the table")
        use = exact
    elif matches:
        est_part = CheckResult(CHECK, Status.UNRESOLVED,
                               f"{m} matches only with {matches[0][0]} (reference category may differ)")
        use = matches
    else:
        est_part = CheckResult(CHECK, Status.INCONSISTENT,
                               f"{m} does not match the table under any rounding convention")
        use = [("as given", cor, cc) for cor, cc in _variants(cells)]
    details["matched"] = [{"orientation": n, "haldane": cor} for n, cor, _ in matches]

    parts = {"estimate": est_part}
    if ci_ivs is not None:
        fits, tried = False, []
        for _, _, cc in use:
            ci = _ci(m, *cc, z)
            if ci is None:
                continue
            lo, hi = ci[0] * k, ci[1] * k
            tried.append([lo, hi])
            tol = 1e-9
            if (float(ci_ivs[0].lo) - tol <= lo <= float(ci_ivs[0].hi) + tol
                    and float(ci_ivs[1].lo) - tol <= hi <= float(ci_ivs[1].hi) + tol):
                fits = True
        details["computed_ci"] = tried
        method = _DEFAULT_CI[m]
        if not tried:
            parts["ci"] = unassessable(CHECK, f"{method} CI undefined for this table")
        elif fits:
            parts["ci"] = CheckResult(CHECK, Status.CONSISTENT, f"CI matches the {method} interval")
        elif ci_method is not None:
            parts["ci"] = CheckResult(CHECK, Status.INCONSISTENT, f"CI does not match the declared {method} interval")
        else:
            parts["ci"] = CheckResult(CHECK, Status.UNRESOLVED,
                                      f"CI does not match the {method} interval (another CI method may have been used)")

    status = max((r.status for r in parts.values()), key=_ORDER.get)
    details["parts"] = {key: {"status": r.status.value, "reason": r.reason} for key, r in parts.items()}
    reasons = [f"{key}: {r.reason}" for key, r in parts.items() if r.status is status]
    return CheckResult(CHECK, status, "; ".join(reasons), details)
