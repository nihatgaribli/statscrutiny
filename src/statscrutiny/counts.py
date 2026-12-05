"""Counts, percentages and totals.

Checks (interval logic as in rounding.py; counts and denominators are exact):

1. check_percentage(count, denominator, percent): is 100*count/denominator inside
   the printed percentage interval? If not, but an alternative denominator the
   article reports (e.g. randomised vs analysed) fits, the result is UNRESOLVED.
2. check_percentage_granularity(percent, n): with no count printed, is there any
   integer count c in [0, n] with 100*c/n inside the printed interval? (The GRIM
   idea applied to proportions; Brown & Heathers 2017.)
3. check_count_sum(parts, total, ...): category counts against the reported total.
4. check_percentage_sum(parts, ...): printed percentages of one variable against 100
   (each one is an interval).
Sums are checked ONLY when the caller asserts that the categories are mutually
exclusive (no multi-select item); otherwise UNASSESSABLE. Only over-summing is an
error: parts that add up to MORE than the total (or percentages that must exceed
100) are INCONSISTENT. Under-summing is UNRESOLVED, because an unreported
category ("missing", "other", "declined") can explain it even when the article
presents the list as complete.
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
    """Category counts of one variable against the reported total.

    Args:
        parts: printed counts of the categories (int or digit strings).
        total: printed total.
        exhaustive: the article presents the categories as complete. Recorded in
            details; under-summing stays UNRESOLVED either way.
        mutually_exclusive: required. Each participant is in at most one category.

    Returns CONSISTENT if the parts add up to the total, INCONSISTENT if they add
    up to more, UNRESOLVED if they add up to less.
    """
    if not mutually_exclusive:
        return unassessable(CHECK_SUM, "categories not established as mutually exclusive")
    try:
        ps = [exact_int(p) for p in parts]
        t = exact_int(total)
    except (ValueError, TypeError) as e:
        return unassessable(CHECK_SUM, f"invalid input: {e}")
    s = sum(ps)
    details = {"parts": ps, "sum": s, "total": t, "exhaustive": exhaustive}
    if s == t:
        return CheckResult(CHECK_SUM, Status.CONSISTENT, "counts sum to total", details)
    if s > t:
        return CheckResult(CHECK_SUM, Status.INCONSISTENT,
                           f"counts sum to {s}, more than the reported total {t}", details)
    return CheckResult(CHECK_SUM, Status.UNRESOLVED,
                       f"counts sum to {s}, less than the reported total {t} (an unreported category could explain it)",
                       details)


def check_percentage_sum(parts, exhaustive: bool = False, mutually_exclusive: bool = False,
                         target: str = "100") -> CheckResult:
    """Printed percentages of mutually exclusive categories of one variable against 100.

    Each printed percentage is an interval (rounding or truncation). INCONSISTENT
    only if even the smallest compatible values add up to more than 100;
    UNRESOLVED if even the largest add up to less than 100.
    """
    if not mutually_exclusive:
        return unassessable(CHECK_SUM, "categories not established as mutually exclusive")
    try:
        ivs = [printed_interval(p) for p in parts]
    except (ValueError, TypeError) as e:
        return unassessable(CHECK_SUM, f"invalid input: {e}")
    lo, hi = sum(i.lo for i in ivs), sum(i.hi for i in ivs)
    tgt = Fraction(int(target))
    details = {"parts": list(parts), "min_sum": float(lo), "max_sum": float(hi), "exhaustive": exhaustive}
    if lo <= tgt <= hi:
        return CheckResult(CHECK_SUM, Status.CONSISTENT, "percentages can sum to 100", details)
    if lo > tgt:
        return CheckResult(CHECK_SUM, Status.INCONSISTENT,
                           "percentages exceed 100 under every rounding convention", details)
    return CheckResult(CHECK_SUM, Status.UNRESOLVED,
                       "percentages sum to less than 100 (an unreported category could explain it)", details)
