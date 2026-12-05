"""Confidence interval, point estimate and p-value consistency.

For an estimate reported with a (1 - a) confidence interval [L, U] and a p-value:

1. Order (any CI method): L <= estimate <= U must be possible for some compatible
   values of the printed numbers. Otherwise INCONSISTENT.
2. Significance direction (Wald-type duality): a (1 - a) CI that excludes the null
   value implies p < a; a CI that contains it implies p >= a. A mismatch is
   INCONSISTENT only when the caller declares that the CI and the p-value come from
   the same Wald-type test (`same_test=True`); otherwise it is UNRESOLVED, because
   articles often pair a Wald CI with a p-value from another test (likelihood
   ratio, exact, permutation, mixed model, ...).
3. Recomputed p (only with `same_test=True` and a declared reference
   distribution, 'z' or 't' with df): the CI must be symmetric on the working
   scale (difference scale, or log scale for ratio measures). Then
   SE = (U - L) / (2 q), with q the 1 - a/2 quantile, and the test statistic is
   (estimate - null) / SE. The p range over all compatible printed values is
   compared with the reported p, as in pvalues.py. When the CI is not symmetric
   within rounding, this part is skipped (the CI is not a Wald interval on this
   scale) and reported in the details.

Ratio measures (odds ratio, risk ratio, hazard ratio) use `scale='ratio'`: all
printed numbers must be positive and the checks run on the log scale; the null
value is then 1 by default. Printed numbers are intervals (rounding or
truncation; rounding.py) and the transformation is monotone, so the bounds carry
over exactly.

References: Altman DG, Bland JM. How to obtain the P value from a confidence
interval. BMJ 2011;343:d2304. Altman DG, Bland JM. How to obtain the confidence
interval from a P value. BMJ 2011;343:d2090.
"""

from __future__ import annotations

import math

from scipy import stats

from .pvalues import _COMP, _reported_set
from .result import CheckResult, Status, unassessable
from .rounding import parse_printed, printed_interval

CHECK = "ci"
_ORDER = {Status.INCONSISTENT: 3, Status.UNRESOLVED: 2, Status.CONSISTENT: 1, Status.UNASSESSABLE: 0}


def _iv(text: str, ratio: bool) -> tuple[float, float]:
    iv = printed_interval(text)
    lo, hi = float(iv.lo), float(iv.hi)
    if not ratio:
        return lo, hi
    if hi <= 0:
        raise ValueError(f"ratio measure must be positive: {text!r}")
    return math.log(max(lo, 1e-300)), math.log(hi)


def _combine(parts: dict[str, CheckResult]) -> Status:
    worst = max((r.status for r in parts.values()), key=_ORDER.get)
    return worst


def check_ci_pvalue(estimate: str, lower: str, upper: str, p: str | None = None, comparator: str = "=",
                    level: str = "95", scale: str = "difference", null: str | None = None,
                    same_test: bool = False, distribution: str | None = None, df=None) -> CheckResult:
    """Check a reported estimate, its confidence interval and (optionally) its p-value.

    Args:
        estimate, lower, upper: printed point estimate and CI limits, as strings.
        p: printed p-value or bound (None: only the order check runs; with
            comparator 'ns' no number is needed).
        comparator: '=', '<', '>', '<=', '>=' or 'ns'.
        level: confidence level in percent, e.g. '95' or '90'.
        scale: 'difference' (mean difference, regression coefficient, risk
            difference, ...) or 'ratio' (OR, RR, HR; checked on the log scale).
        null: null value on the reported scale; default 0 (difference) or 1 (ratio).
        same_test: the article establishes that the CI and the p-value come from
            the same Wald-type test. Without it, a direction mismatch is UNRESOLVED
            and p is not recomputed.
        distribution: 'z' or 't' (with df) to recompute p from the CI.
        df: degrees of freedom for distribution 't'.

    Returns:
        CheckResult; `details["parts"]` holds the outcome of each sub-check
        ('order', 'direction', 'recomputed_p').
    """
    if scale not in ("difference", "ratio"):
        return unassessable(CHECK, f"unknown scale {scale!r}")
    ratio = scale == "ratio"
    comp = _COMP.get(str(comparator).strip().lower() if comparator else "=")
    if comp is None:
        return unassessable(CHECK, f"unknown comparator {comparator!r}")
    try:
        lv = float(parse_printed(level).value)
        if not 0 < lv < 100:
            raise ValueError("level must be between 0 and 100")
        a = 1 - lv / 100
        e_lo, e_hi = _iv(estimate, ratio)
        l_lo, l_hi = _iv(lower, ratio)
        u_lo, u_hi = _iv(upper, ratio)
        null_v = float(parse_printed(null).value) if null is not None else (1.0 if ratio else 0.0)
        if ratio:
            if null_v <= 0:
                raise ValueError("null of a ratio measure must be positive")
            null_v = math.log(null_v)
        reported = _reported_set(p, comp, a) if (p is not None or comp == "ns") else None
    except (ValueError, TypeError) as e:
        return unassessable(CHECK, f"invalid input: {e}")

    details = {"scale": scale, "level": lv, "null": null if null is not None else ("1" if ratio else "0"),
               "same_test": same_test}
    parts: dict[str, CheckResult] = {}

    # 1. order
    if l_lo > u_hi:
        parts["order"] = CheckResult(CHECK, Status.INCONSISTENT, "lower limit exceeds upper limit")
    elif e_hi < l_lo or e_lo > u_hi:
        parts["order"] = CheckResult(CHECK, Status.INCONSISTENT, "estimate lies outside its confidence interval")
    else:
        parts["order"] = CheckResult(CHECK, Status.CONSISTENT, "estimate can lie inside its confidence interval")

    # 2. direction
    if reported is None:
        parts["direction"] = unassessable(CHECK, "no p-value reported")
    else:
        excludes = l_lo > null_v or u_hi < null_v        # every compatible CI excludes the null
        includes = l_hi <= null_v <= u_lo                 # every compatible CI contains the null
        p_lo, p_hi = float(reported.lo), float(reported.hi)
        conflict = None
        if excludes and p_lo >= a:
            conflict = f"CI excludes the null but p >= {a:g} is reported"
        elif includes and p_hi < a:
            conflict = f"CI contains the null but p < {a:g} is reported"
        if conflict is None:
            parts["direction"] = CheckResult(CHECK, Status.CONSISTENT, "CI and p agree on significance")
        elif same_test:
            parts["direction"] = CheckResult(CHECK, Status.INCONSISTENT, conflict)
        else:
            parts["direction"] = CheckResult(CHECK, Status.UNRESOLVED,
                                             conflict + " (CI and p may come from different methods)")

    # 3. recomputed p
    parts["recomputed_p"] = _recompute(e_lo, e_hi, l_lo, l_hi, u_lo, u_hi, null_v, a, reported, same_test,
                                       distribution, df, details)

    status = _combine(parts)
    details["parts"] = {k: {"status": r.status.value, "reason": r.reason} for k, r in parts.items()}
    reasons = [f"{k}: {r.reason}" for k, r in parts.items() if r.status is status]
    return CheckResult(CHECK, status, "; ".join(reasons), details)


def _recompute(e_lo, e_hi, l_lo, l_hi, u_lo, u_hi, null_v, a, reported, same_test, distribution, df,
               details) -> CheckResult:
    if reported is None:
        return unassessable(CHECK, "no p-value reported")
    if not same_test:
        return unassessable(CHECK, "CI and p not declared to come from the same Wald-type test")
    if distribution not in ("z", "t"):
        return unassessable(CHECK, "reference distribution not declared ('z' or 't')")
    if distribution == "t":
        try:
            dfv = float(parse_printed(str(df)).value)
            if dfv <= 0:
                raise ValueError
        except (ValueError, TypeError):
            return unassessable(CHECK, "distribution 't' needs a positive df")
        q = float(stats.t.ppf(1 - a / 2, dfv))
        sf = lambda x: float(2 * stats.t.sf(x, dfv))  # noqa: E731
    else:
        q = float(stats.norm.ppf(1 - a / 2))
        sf = lambda x: float(2 * stats.norm.sf(x))  # noqa: E731

    m_lo, m_hi = (l_lo + u_lo) / 2, (l_hi + u_hi) / 2
    if m_hi < e_lo or m_lo > e_hi:
        return unassessable(CHECK, "CI not symmetric around the estimate on this scale; p not recomputed")
    c_lo, c_hi = max(e_lo, m_lo), min(e_hi, m_hi)       # centre compatible with estimate and CI
    h_lo, h_hi = max((u_lo - l_hi) / 2, 0.0), (u_hi - l_lo) / 2
    if h_hi <= 0:
        return unassessable(CHECK, "CI has zero width")
    d_lo = 0.0 if c_lo <= null_v <= c_hi else min(abs(c_lo - null_v), abs(c_hi - null_v))
    d_hi = max(abs(c_lo - null_v), abs(c_hi - null_v))
    s_lo = q * d_lo / h_hi
    s_hi = math.inf if h_lo == 0 else q * d_hi / h_lo
    p_lo, p_hi = (0.0 if math.isinf(s_hi) else sf(s_hi)), sf(s_lo)
    details["recomputed_p"] = [p_lo, p_hi]
    if p_lo <= float(reported.hi) and float(reported.lo) <= p_hi:
        return CheckResult(CHECK, Status.CONSISTENT, "p recomputed from the CI matches the reported p")
    return CheckResult(CHECK, Status.INCONSISTENT,
                       f"p recomputed from the CI ({p_lo:.4g} to {p_hi:.4g}) does not match the reported p")
