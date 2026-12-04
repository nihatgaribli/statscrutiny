"""Test statistics vs reported p-values.

Method (after statcheck; Epskamp & Nuijten, R package `statcheck`; Nuijten et al.
2016, Behavior Research Methods 48:1205-1226), with stricter conservatism:

1. The printed test statistic is an interval (see rounding.py: rounding or
   truncation). Integer degrees of freedom are exact; non-integer printed df
   (e.g. Welch's t(45.3)) are intervals too.
2. p is recomputed over the whole interval. p is monotone in |statistic|, so the
   endpoints bound it; df intervals are evaluated on a small grid.
     t:    p = 2 * P(T_df > |t|)            (one-tailed: half of that)
     z:    p = 2 * P(Z > |z|)               (one-tailed: half)
     r:    t = r * sqrt(df / (1 - r^2)), df = n - 2, then as t
     F:    p = P(F_{df1,df2} > F)           (upper tail only)
     chi2: p = P(X^2_df > x)                (upper tail only)
3. The reported p is a set: "p = .034" -> interval under rounding/truncation;
   "p < b" -> [0, b]; "p > b" -> [b, 1]; "ns" -> [alpha, 1]. Inequality bounds
   are exact thresholds and inclusive.
4. CONSISTENT if the recomputed range meets the reported set under at least one
   supported interpretation. When the number of tails is unstated, both one- and
   two-tailed are supported for t, z and r.
   UNRESOLVED if inconsistent as reported but consistent if integer df were a
   rounded Welch df (t tests only).
   INCONSISTENT otherwise; `details["crosses_alpha"]` is True when, under every
   supported interpretation, the recomputed p lies on the other side of alpha
   (default .05) from the reported p (a "gross" inconsistency in statcheck terms).
   UNASSESSABLE for adjusted p-values, missing df, invalid inputs.

Two modes, always computed together:
  * lenient (default, used for flags): printed numbers may come from rounding
    to nearest OR truncation, as the proposal pre-specifies.
  * strict (sensitivity analysis): round-to-nearest only, closer to statcheck.
Every result carries the other mode's outcome in `details["strict"]` (or
`details["lenient"]` when mode="strict"); `check_pvalue_both` returns both.
Strict is never more permissive than lenient: strict-consistent implies
lenient-consistent.
"""

from __future__ import annotations

import math
from fractions import Fraction

from scipy import stats

from .result import CheckResult, Status, unassessable
from .rounding import Interval, parse_printed, printed_interval

CHECK = "pvalue"
TESTS = {"t", "z", "r", "F", "chi2"}
MODES = ("lenient", "strict")
_COMP = {"=": "=", "==": "=", "<": "<", ">": ">", "<=": "<=", "≤": "<=", ">=": ">=", "≥": ">=",
         "ns": "ns", "n.s.": "ns"}


def _df_values(df: str | int | None, assume_rounded: bool, truncation: bool = True) -> list[float] | None:
    """Grid of df values compatible with the printed df."""
    if df is None:
        return None
    s = str(df).strip()
    p = parse_printed(s)
    if p.value <= 0:
        raise ValueError("df must be positive")
    if p.decimals == 0 and not assume_rounded:
        return [float(p.value)]
    if p.decimals:
        iv = printed_interval(s, truncation)
    else:
        iv = Interval(p.value - Fraction(1, 2), p.value + Fraction(1, 2))
    lo, hi = max(float(iv.lo), 1e-6), float(iv.hi)
    return [lo + (hi - lo) * k / 6 for k in range(7)]


def _p_upper(test: str, x: float, df1: float | None, df2: float | None) -> float:
    """Two-tailed p for t/z/r (x already |t| or |z|), upper-tail p for F/chi2."""
    if math.isinf(x):
        return 0.0
    if test == "t":
        return float(2 * stats.t.sf(x, df1))
    if test == "z":
        return float(2 * stats.norm.sf(x))
    if test == "F":
        return float(stats.f.sf(x, df1, df2))
    if test == "chi2":
        return float(stats.chi2.sf(x, df1))
    raise ValueError(test)


def _r_to_t(r: float, df: float) -> float:
    if r >= 1:
        return math.inf
    return r * math.sqrt(df / (1 - r * r))


def recompute_range(test: str, stat: str, df1=None, df2=None, n=None,
                    df_rounded: bool = False, truncation: bool = True) -> tuple[float, float]:
    """Range [min, max] of the two-tailed (t, z, r) or upper-tail (F, chi2) p over all compatible inputs."""
    iv = printed_interval(stat, truncation)
    if test in ("t", "z", "r"):
        iv = iv.abs()
    else:
        iv = Interval(max(iv.lo, Fraction(0)), max(iv.hi, Fraction(0)))
    lo, hi = float(iv.lo), float(iv.hi)

    if test == "r":
        if df1 is None and n is not None:
            df1 = str(int(n) - 2)
        hi = min(hi, 1.0)
        if lo >= 1.0:
            raise ValueError("|r| >= 1")
    d1 = _df_values(df1, df_rounded, truncation) if test != "z" else [None]
    d2 = _df_values(df2, df_rounded, truncation) if test == "F" else [None]
    if test in ("t", "r", "F", "chi2") and d1 is None:
        raise ValueError("df missing")
    if test == "F" and d2 is None:
        raise ValueError("df2 missing")

    ps = []
    for a in d1:
        for b in d2:
            for x in (lo, hi):
                xx = _r_to_t(x, a) if test == "r" else x
                ps.append(_p_upper("t" if test == "r" else test, xx, a, b))
    return min(ps), max(ps)


def _reported_set(p: str, comparator: str, alpha: float, truncation: bool = True) -> Interval:
    if comparator == "ns":
        return Interval(Fraction(alpha), Fraction(1))
    if comparator == "=":
        iv = printed_interval(p, truncation)
        return Interval(max(iv.lo, Fraction(0)), min(iv.hi, Fraction(1)))
    b = parse_printed(p).value
    if not 0 <= b <= 1:
        raise ValueError("p bound outside [0, 1]")
    if comparator in ("<", "<="):
        if b == 0:
            raise ValueError("p < 0 is not a valid report")
        return Interval(Fraction(0), b)
    return Interval(b, Fraction(1))


def _overlaps(lo: float, hi: float, s: Interval) -> bool:
    return lo <= float(s.hi) and float(s.lo) <= hi


def _evaluate(test, stat, p, comp, df1, df2, n, tails, alpha, truncation: bool) -> CheckResult:
    """Core check under one rounding regime (truncation allowed or not)."""
    mode = "lenient" if truncation else "strict"
    try:
        reported = _reported_set(p, comp, alpha, truncation) if comp == "ns" or p is not None else None
        if reported is None:
            return unassessable(CHECK, "no p-value reported", mode=mode)
        p2_lo, p2_hi = recompute_range(test, stat, df1, df2, n, truncation=truncation)
    except (ValueError, TypeError) as e:
        return unassessable(CHECK, f"cannot recompute: {e}", mode=mode)

    if test in ("t", "z", "r"):
        tails_supported = {"two": ["two"], "one": ["one"], None: ["two", "one"]}[tails]
    else:
        tails_supported = ["upper"]
    ranges = {k: ((p2_lo / 2, p2_hi / 2) if k == "one" else (p2_lo, p2_hi)) for k in tails_supported}
    details = {"mode": mode, "recomputed": {k: [lo, hi] for k, (lo, hi) in ranges.items()},
               "reported_set": list(reported.as_floats()), "comparator": comp}

    fits = [k for k, (lo, hi) in ranges.items() if _overlaps(lo, hi, reported)]
    if fits:
        reason = "recomputed p compatible with reported p"
        if fits == ["one"]:
            reason += " only under a one-tailed test (tails unstated)"
        return CheckResult(CHECK, Status.CONSISTENT, reason, details | {"interpretations": fits})

    if test == "t" and str(df1).strip().isdigit():
        lo_w, hi_w = recompute_range(test, stat, df1, df2, n, df_rounded=True, truncation=truncation)
        alt = {k: ((lo_w / 2, hi_w / 2) if k == "one" else (lo_w, hi_w)) for k in tails_supported}
        if any(_overlaps(lo, hi, reported) for lo, hi in alt.values()):
            return CheckResult(CHECK, Status.UNRESOLVED,
                               "inconsistent with integer df; consistent if df were rounded (e.g. Welch)",
                               details | {"recomputed_df_rounded": {k: list(v) for k, v in alt.items()}})

    # "p < .05" and a truncated "p = .04" (set [.035, .05]) both claim significance.
    reported_sig = float(reported.hi) <= alpha
    reported_nonsig = float(reported.lo) >= alpha
    if reported_sig:
        crosses = all(lo >= alpha for lo, _ in ranges.values())
    elif reported_nonsig:
        crosses = all(hi < alpha for _, hi in ranges.values())
    else:
        crosses = False
    rule = "every rounding/truncation convention" if truncation else "round-to-nearest"
    return CheckResult(CHECK, Status.INCONSISTENT,
                       f"recomputed p incompatible with reported p under {rule}"
                       + (" and changes significance at alpha" if crosses else ""),
                       details | {"crosses_alpha": crosses})


def _summary(r: CheckResult) -> dict:
    return {"status": r.status.value, "reason": r.reason, "crosses_alpha": r.details.get("crosses_alpha")}


def check_pvalue_both(test: str, stat: str, p: str | None, comparator: str = "=", df1=None, df2=None,
                      n=None, tails: str | None = None, adjusted: bool = False,
                      alpha: float = 0.05) -> dict[str, CheckResult]:
    """Return {'lenient': CheckResult, 'strict': CheckResult} for one reported test."""
    pre = None
    if adjusted:
        pre = "adjusted or corrected p-value cannot be recomputed from the statistic"
    elif test not in TESTS:
        pre = f"unsupported test {test!r}"
    comp = _COMP.get(str(comparator).strip().lower() if comparator else "=")
    if pre is None and comp is None:
        pre = f"unknown comparator {comparator!r}"
    if pre is None and tails not in (None, "one", "two"):
        pre = f"unknown tails {tails!r}"
    if pre is not None:
        return {m: unassessable(CHECK, pre, mode=m) for m in MODES}
    return {"lenient": _evaluate(test, stat, p, comp, df1, df2, n, tails, alpha, truncation=True),
            "strict": _evaluate(test, stat, p, comp, df1, df2, n, tails, alpha, truncation=False)}


def check_pvalue(test: str, stat: str, p: str | None, comparator: str = "=", df1=None, df2=None,
                 n=None, tails: str | None = None, adjusted: bool = False, alpha: float = 0.05,
                 mode: str = "lenient") -> CheckResult:
    """Check one reported test result such as t(28) = 2.20, p = .036.

    Args:
        test: 't', 'z', 'r', 'F' or 'chi2'.
        stat: printed statistic as a string (sign and trailing zeros preserved).
        p: printed p-value or bound as a string (None only with comparator 'ns').
        comparator: '=', '<', '>', '<=', '>=' or 'ns'.
        df1, df2: degrees of freedom as printed (df2 only for F). For r, df1 = n - 2
            or give n instead.
        tails: 'one', 'two' or None (unstated: both accepted for t, z, r).
        adjusted: True for multiplicity-adjusted, corrected or otherwise
            non-reconstructable p-values -> UNASSESSABLE.
        mode: 'lenient' (rounding or truncation; used for flags) or 'strict'
            (round-to-nearest only). The other mode's outcome is attached as
            details['strict'] or details['lenient'].
    """
    if mode not in MODES:
        raise ValueError(f"mode must be one of {MODES}")
    both = check_pvalue_both(test, stat, p, comparator, df1, df2, n, tails, adjusted, alpha)
    main, other = both[mode], both["strict" if mode == "lenient" else "lenient"]
    other_key = "strict" if mode == "lenient" else "lenient"
    return CheckResult(main.check, main.status, main.reason, main.details | {other_key: _summary(other)})
