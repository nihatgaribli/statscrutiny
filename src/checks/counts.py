"""Counts, percentages and totals.

Checks (interval logic as in rounding.py; counts and denominators are exact):

1. check_percentage(count, denominator, percent): is 100*count/denominator inside
   the printed percentage interval? If not, but an alternative denominator the
   article reports (e.g. randomised vs analysed) fits, the result is UNRESOLVED.
2. check_percentage_granularity(percent, n): with no count printed, is there any
   integer count c in [0, n] with 100*c/n inside the printed interval? (The GRIM
   idea applied to proportions; Brown & Heathers 2017.)
3. check_count_sum(parts, total, ...): parts must add up to the total exactly.
4. check_percentage_sum(parts, ...): printed percentages of one variable must be
   able to add up to 100 (each one is an interval).
Sums are checked ONLY when the caller asserts the categories are exhaustive and
mutually exclusive (no unreported "missing"/"other" category, no multi-select);
otherwise UNASSESSABLE.
"""

from __future__ import annotations

import math
from fractions import Fraction

from .result import CheckResult, Status, unassessable
from .rounding import exact_int, printed_interval

CHECK_PCT = "percentage"
CHECK_SUM = "sum"


def _pct_fits(count: int, denom: int, percent: str) -> bool:
    return printed_interval(percent).contains(Fraction(100 * count, denom))


def check_percentage(count, denominator, percent: str, alt_denominators=()) -> CheckResult:
    """Check a printed 'count (percent%)' against its denominator."""
    try:
        c, d = exact_int(count), exact_int(denominator)
        alts = [exact_int(a) for a in alt_denominators]
        printed_interval(percent)
    except (ValueError, TypeError) as e:
        return unassessable(CHECK_PCT, f"invalid input: {e}")
    if d == 0:
        return unassessable(CHECK_PCT, "denominator is zero")
    details = {"count": c, "denominator": d, "percent": percent, "exact": float(Fraction(100 * c, d))}
    if c > d:
        return CheckResult(CHECK_PCT, Status.INCONSISTENT, "count exceeds denominator", details)
    if _pct_fits(c, d, percent):
        return CheckResult(CHECK_PCT, Status.CONSISTENT, "percentage matches count/denominator", details)
    fitting = [a for a in alts if a > 0 and c <= a and _pct_fits(c, a, percent)]
    if fitting:
        return CheckResult(CHECK_PCT, Status.UNRESOLVED,
                           "percentage matches only an alternative denominator", details | {"fits": fitting})
    return CheckResult(CHECK_PCT, Status.INCONSISTENT,
                       "percentage does not match count/denominator under any rounding convention", details)


def check_percentage_granularity(percent: str, n) -> CheckResult:
    """Is a printed percentage achievable as c/n for an integer count c?"""
    try:
        n = exact_int(n)
        iv = printed_interval(percent)
    except (ValueError, TypeError) as e:
        return unassessable(CHECK_PCT, f"invalid input: {e}")
    if n == 0:
        return unassessable(CHECK_PCT, "n is zero")
    lo = max(math.ceil(iv.lo * n / 100), 0)
    hi = min(math.floor(iv.hi * n / 100), n)
    details = {"percent": percent, "n": n}
    if lo <= hi:
        return CheckResult(CHECK_PCT, Status.CONSISTENT, "some integer count gives this percentage",
                           details | {"counts": list(range(lo, min(hi, lo + 5) + 1))})
    return CheckResult(CHECK_PCT, Status.INCONSISTENT, "no integer count out of n gives this percentage", details)


def check_count_sum(parts, total, exhaustive: bool = False, mutually_exclusive: bool = False) -> CheckResult:
    """Category counts of one variable must sum exactly to the reported total."""
    if not (exhaustive and mutually_exclusive):
        return unassessable(CHECK_SUM, "categories not established as exhaustive and mutually exclusive")
    try:
        ps = [exact_int(p) for p in parts]
        t = exact_int(total)
    except (ValueError, TypeError) as e:
        return unassessable(CHECK_SUM, f"invalid input: {e}")
    s = sum(ps)
    details = {"parts": ps, "sum": s, "total": t}
    if s == t:
        return CheckResult(CHECK_SUM, Status.CONSISTENT, "counts sum to total", details)
    return CheckResult(CHECK_SUM, Status.INCONSISTENT, f"counts sum to {s}, reported total {t}", details)


def check_percentage_sum(parts, exhaustive: bool = False, mutually_exclusive: bool = False,
                         target: str = "100") -> CheckResult:
    """Printed percentages of exhaustive, mutually exclusive categories must be able to sum to 100."""
    if not (exhaustive and mutually_exclusive):
        return unassessable(CHECK_SUM, "categories not established as exhaustive and mutually exclusive")
    try:
        ivs = [printed_interval(p) for p in parts]
    except (ValueError, TypeError) as e:
        return unassessable(CHECK_SUM, f"invalid input: {e}")
    lo, hi = sum(i.lo for i in ivs), sum(i.hi for i in ivs)
    tgt = Fraction(int(target))
    details = {"parts": list(parts), "min_sum": float(lo), "max_sum": float(hi)}
    if lo <= tgt <= hi:
        return CheckResult(CHECK_SUM, Status.CONSISTENT, "percentages can sum to 100", details)
    return CheckResult(CHECK_SUM, Status.INCONSISTENT,
                       "percentages cannot sum to 100 under any rounding convention", details)
