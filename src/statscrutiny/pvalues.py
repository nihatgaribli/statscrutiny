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
   rounded Welch df (t tests only); if the caller says the report mentions a
   sphericity correction and an F test (df1 >= 2) fits with both df multiplied
   by some epsilon in [1/df1, 1]; or if the caller says the result is a post hoc
   or pairwise comparison and the reported p is larger than the recomputed p
   (it may be multiplicity-adjusted).
   INCONSISTENT otherwise; `details["crosses_alpha"]` is True when, under every
   supported interpretation, the recomputed p lies on the other side of alpha
   (default .05) from the reported p (a "gross" inconsistency in statcheck terms).
   UNASSESSABLE for adjusted p-values, missing df, invalid inputs, and p-values
   from inference that the statistic and df do not determine (df_method
   'robust', 'permutation', 'bootstrap', 'mixed', 'gee', 'cluster', ...).
5. Approximate df (df_method 'welch', 'satterthwaite', 'kenward-roger'): an integer
   printed df is treated as rounded, so the check is run over df +/- 0.5 and a fit
   there is CONSISTENT rather than UNRESOLVED.
6. Tails: either tail is accepted only for t, z and r (when the number of tails is
   unstated). F and chi-square are always upper-tailed; `tails` is ignored for them.
7. Every result records how the p-value was reported in `details["p_form"]`:
   'exact' (p = .034), 'inequality' (p < .05, p > .10) or 'ns'. Inequality and ns
   reports are checked as sets, so they can be inconsistent only when the whole
   recomputed range lies outside the stated set.

Two modes, always computed together:
  * lenient (default, used for flags): printed numbers may come from rounding
    to nearest OR truncation.
  * strict (sensitivity analysis): round-to-nearest only, closer to statcheck.
Every result carries the other mode's outcome in `details["strict"]` (or
`details["lenient"]` when mode="strict"); `check_pvalue_both` returns both.
Strict is never more permissive than lenient: strict-consistent implies
lenient-consistent.
"""

from __future__ import annotations

import itertools
import math
from fractions import Fraction

from scipy import optimize, stats

from .result import CheckResult, Status, unassessable
from .rounding import Interval, parse_printed, printed_interval

CHECK = "pvalue"
TESTS = {"t", "z", "r", "F", "chi2"}
MODES = ("lenient", "strict")
APPROX_DF = {"welch", "satterthwaite", "kenward-roger"}
NONRECOMPUTABLE_DF = {"robust", "sandwich", "permutation", "bootstrap", "mixed", "multilevel", "gee", "cluster",
                      "nonparametric"}
_DF_ALIASES = {"kenward_roger": "kenward-roger", "kr": "kenward-roger", "welch-satterthwaite": "welch",
               "mixed-model": "mixed", "mixed model": "mixed", "standard": None, "": None}
_COMP = {"=": "=", "==": "=", "<": "<", ">": ">", "<=": "<=", "≤": "<=", ">=": ">=", "≥": ">=",
         "ns": "ns", "n.s.": "ns"}


NUMERIC_TOL = 1e-7   # p-value gaps this small are not treated as evidence of inconsistency


def _df_box(df: str | int | None, assume_rounded: bool, truncation: bool = True) -> tuple[float, float] | None:
    """Interval (lo, hi) of df values compatible with the printed df (lo == hi for an exact integer)."""
    if df is None:
        return None
    s = str(df).strip()
    p = parse_printed(s)
    if p.value <= 0:
        raise ValueError("df must be positive")
    if p.decimals == 0 and not assume_rounded:
        return float(p.value), float(p.value)
    if p.decimals:
        iv = printed_interval(s, truncation)
    else:
        iv = Interval(p.value - Fraction(1, 2), p.value + Fraction(1, 2))
    lo, hi = float(iv.lo), float(iv.hi)
    if lo <= 0 or not math.isfinite(hi):
        raise ValueError("df interval lies outside floating-point range")
    return lo, hi


def _box_extremes(f, box: list[tuple[float, float]]) -> tuple[float, float]:
    """Minimum and maximum of a smooth f over a box: a grid, then bounded local refinement from the best points.

    A coarse grid alone can miss an interior extremum (and so declare a compatible p incompatible); the
    refinement finds it to numerical precision, and NUMERIC_TOL covers what remains.
    """
    var = [i for i, (a, b) in enumerate(box) if b > a]
    if not var:
        v = f(*[a for a, _ in box])
        return v, v
    n = 17 if len(var) == 1 else 9
    grids = [[a + (b - a) * k / (n - 1) for k in range(n)] if b > a else [a] for a, b in box]
    points = list(itertools.product(*grids))
    values = [f(*pt) for pt in points]
    lo_v, hi_v = min(values), max(values)
    ranked = sorted(range(len(points)), key=values.__getitem__)
    bounds = [box[i] for i in var]

    def full(xs, base):
        out = list(base)
        for j, i in enumerate(var):
            out[i] = float(xs[j])
        return out

    for sign, starts in ((1.0, ranked[:3]), (-1.0, ranked[-3:])):
        for k in starts:
            base = points[k]
            res = optimize.minimize(lambda xs: sign * f(*full(xs, base)), [base[i] for i in var],
                                    method="L-BFGS-B", bounds=bounds)
            v = f(*full(res.x, base))
            lo_v, hi_v = min(lo_v, v), max(hi_v, v)
    return lo_v, hi_v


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
    if test == "z":
        ps = [_p_upper("z", x, None, None) for x in (lo, hi)]
        return min(ps), max(ps)
    b1 = _df_box(df1, df_rounded, truncation)
    b2 = _df_box(df2, df_rounded, truncation) if test == "F" else (0.0, 0.0)
    if b1 is None:
        raise ValueError("df missing")
    if b2 is None:
        raise ValueError("df2 missing")

    out_lo, out_hi = math.inf, -math.inf
    for x in (lo, hi):                       # p is monotone in the statistic, so its extremes are at the bounds
        if test == "r":
            f = lambda a, b, x=x: _p_upper("t", _r_to_t(x, a), a, None)  # noqa: E731
        else:
            f = lambda a, b, x=x: _p_upper(test, x, a, b)  # noqa: E731
        e_lo, e_hi = _box_extremes(f, [b1, b2])
        out_lo, out_hi = min(out_lo, e_lo), max(out_hi, e_hi)
    return out_lo, out_hi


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


def _gap(lo: float, hi: float, s: Interval) -> float:
    """Distance between [lo, hi] and the reported set (0 if they overlap)."""
    return max(0.0, lo - float(s.hi), float(s.lo) - hi)


def _p_form(comp: str) -> str:
    return {"=": "exact", "ns": "ns"}.get(comp, "inequality")


def _sphericity_range(stat: str, df1, df2, truncation: bool) -> tuple[float, float] | None:
    """p range of an F test when both df may have been multiplied by a sphericity epsilon in [1/df1, 1]."""
    try:
        d1, d2 = float(str(df1)), float(str(df2))
    except (TypeError, ValueError):
        return None
    if d1 < 2 or d1 != int(d1):
        return None
    iv = printed_interval(stat, truncation)
    lo, hi = max(float(iv.lo), 0.0), max(float(iv.hi), 0.0)
    out_lo, out_hi = math.inf, -math.inf
    for x in (lo, hi):
        e_lo, e_hi = _box_extremes(lambda e, x=x: float(stats.f.sf(x, d1 * e, d2 * e)), [(1 / d1, 1.0)])
        out_lo, out_hi = min(out_lo, e_lo), max(out_hi, e_hi)
    return out_lo, out_hi


def _evaluate(test, stat, p, comp, df1, df2, n, tails, alpha, truncation: bool,
              df_approx: bool = False, sphericity: bool = False, possibly_adjusted: bool = False) -> CheckResult:
    """Core check under one rounding regime (truncation allowed or not)."""
    mode = "lenient" if truncation else "strict"
    try:
        if test in ("F", "chi2") and parse_printed(stat).value < 0:
            return CheckResult(CHECK, Status.INCONSISTENT, f"{test} statistic cannot be negative",
                               {"mode": mode, "comparator": comp, "p_form": _p_form(comp), "crosses_alpha": False})
        if comp == "<" and p is not None and parse_printed(p).value == 0:
            return CheckResult(CHECK, Status.INCONSISTENT, "a p-value cannot be below 0 (reported p < 0)",
                               {"mode": mode, "comparator": comp, "p_form": "inequality", "crosses_alpha": False})
        reported = _reported_set(p, comp, alpha, truncation) if comp == "ns" or p is not None else None
        if reported is None:
            return unassessable(CHECK, "no p-value reported", mode=mode)
        p2_lo, p2_hi = recompute_range(test, stat, df1, df2, n, df_rounded=df_approx, truncation=truncation)
    except (ValueError, TypeError) as e:
        return unassessable(CHECK, f"cannot recompute: {e}", mode=mode)

    if test in ("t", "z", "r"):
        tails_supported = {"two": ["two"], "one": ["one"], None: ["two", "one"]}[tails]
    else:
        tails_supported = ["upper"]
    ranges = {k: ((p2_lo / 2, p2_hi / 2) if k == "one" else (p2_lo, p2_hi)) for k in tails_supported}
    details = {"mode": mode, "recomputed": {k: [lo, hi] for k, (lo, hi) in ranges.items()},
               "reported_set": list(reported.as_floats()), "comparator": comp, "p_form": _p_form(comp),
               "df_approximate": df_approx}

    fits = [k for k, (lo, hi) in ranges.items() if _overlaps(lo, hi, reported)]
    if fits:
        reason = "recomputed p compatible with reported p"
        if fits == ["one"]:
            reason += " only under a one-tailed test (tails unstated)"
        return CheckResult(CHECK, Status.CONSISTENT, reason, details | {"interpretations": fits})

    if test == "t" and not df_approx and str(df1).strip().isdigit():
        lo_w, hi_w = recompute_range(test, stat, df1, df2, n, df_rounded=True, truncation=truncation)
        alt = {k: ((lo_w / 2, hi_w / 2) if k == "one" else (lo_w, hi_w)) for k in tails_supported}
        if any(_overlaps(lo, hi, reported) for lo, hi in alt.values()):
            return CheckResult(CHECK, Status.UNRESOLVED,
                               "inconsistent with integer df; consistent if df were rounded (e.g. Welch)",
                               details | {"recomputed_df_rounded": {k: list(v) for k, v in alt.items()}})

    if sphericity and test == "F":
        rng = _sphericity_range(stat, df1, df2, truncation)
        if rng is not None and _gap(rng[0], rng[1], reported) <= NUMERIC_TOL:
            return CheckResult(CHECK, Status.UNRESOLVED,
                               "inconsistent with the printed df; consistent with a sphericity-corrected p "
                               "(e.g. Greenhouse-Geisser), which the document mentions",
                               details | {"recomputed_sphericity": list(rng)})

    if possibly_adjusted and float(reported.hi) >= min(lo for lo, _ in ranges.values()):
        return CheckResult(CHECK, Status.UNRESOLVED,
                           "reported p is larger than the recomputed p; consistent with a multiplicity-adjusted "
                           "p (post hoc or pairwise comparison)", details)

    if min(_gap(lo, hi, reported) for lo, hi in ranges.values()) <= NUMERIC_TOL:
        return CheckResult(CHECK, Status.UNRESOLVED,
                           "recomputed p differs from the reported p only within numerical precision", details)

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


def _norm_df_method(df_method: str | None) -> str | None:
    if df_method is None:
        return None
    m = " ".join(str(df_method).strip().lower().split())
    return _DF_ALIASES.get(m, m)


def check_pvalue_both(test: str, stat: str, p: str | None, comparator: str = "=", df1=None, df2=None,
                      n=None, tails: str | None = None, adjusted: bool = False,
                      alpha: float = 0.05, df_method: str | None = None, sphericity: bool = False,
                      possibly_adjusted: bool = False) -> dict[str, CheckResult]:
    """Return {'lenient': CheckResult, 'strict': CheckResult} for one reported test.

    Arguments as in `check_pvalue`.
    """
    pre = None
    method = _norm_df_method(df_method)
    if adjusted:
        pre = "adjusted or corrected p-value cannot be recomputed from the statistic"
    elif method in NONRECOMPUTABLE_DF:
        pre = f"p-value from {method} inference cannot be recomputed from the statistic and df"
    elif method is not None and method not in APPROX_DF:
        pre = f"unknown df_method {df_method!r}"
    elif test not in TESTS:
        pre = f"unsupported test {test!r}"
    comp = _COMP.get(str(comparator).strip().lower() if comparator else "=")
    if pre is None and comp is None:
        pre = f"unknown comparator {comparator!r}"
    if pre is None and tails not in (None, "one", "two"):
        pre = f"unknown tails {tails!r}"
    if pre is not None:
        return {m: unassessable(CHECK, pre, mode=m) for m in MODES}
    approx = method in APPROX_DF
    kw = dict(df_approx=approx, sphericity=sphericity, possibly_adjusted=possibly_adjusted)
    return {"lenient": _evaluate(test, stat, p, comp, df1, df2, n, tails, alpha, truncation=True, **kw),
            "strict": _evaluate(test, stat, p, comp, df1, df2, n, tails, alpha, truncation=False, **kw)}


def check_pvalue(test: str, stat: str, p: str | None, comparator: str = "=", df1=None, df2=None,
                 n=None, tails: str | None = None, adjusted: bool = False, alpha: float = 0.05,
                 mode: str = "lenient", df_method: str | None = None, sphericity: bool = False,
                 possibly_adjusted: bool = False) -> CheckResult:
    """Check one reported test result such as t(28) = 2.20, p = .036.

    Method after statcheck (Nuijten et al., 2016; Epskamp & Nuijten, R package
    statcheck): p is recomputed from the test statistic and df. Here every printed
    number is an interval, and a result is INCONSISTENT only if no compatible
    statistic, df, rounding convention and supported number of tails reproduces
    the reported p.

    Args:
        test: 't', 'z', 'r', 'F' or 'chi2'.
        stat: printed statistic as a string (sign and trailing zeros preserved).
        p: printed p-value or bound as a string (None only with comparator 'ns').
        comparator: '=', '<', '>', '<=', '>=' or 'ns'.
        df1, df2: degrees of freedom as printed (df2 only for F). For r, df1 = n - 2
            or give n instead.
        tails: 'one', 'two' or None (unstated: both accepted for t, z, r). Ignored
            for F and chi2, which are always upper-tailed.
        adjusted: True for multiplicity-adjusted, corrected or otherwise
            non-reconstructable p-values -> UNASSESSABLE.
        alpha: significance level for the `crosses_alpha` flag.
        mode: 'lenient' (rounding or truncation; used for flags) or 'strict'
            (round-to-nearest only). The other mode's outcome is attached as
            details['strict'] or details['lenient'].
        df_method: None for ordinary df. 'welch', 'satterthwaite' or
            'kenward-roger' for approximate df (an integer printed df is then
            treated as rounded). 'robust', 'sandwich', 'permutation', 'bootstrap',
            'mixed', 'multilevel', 'gee', 'cluster' or 'nonparametric' make the
            result UNASSESSABLE: such p-values are not determined by the
            statistic and df.
        sphericity: the report mentions a sphericity correction (Greenhouse-Geisser,
            Huynh-Feldt). An F test with df1 >= 2 that is inconsistent with the
            printed df but consistent when both df are multiplied by some epsilon in
            [1/df1, 1] is then UNRESOLVED.
        possibly_adjusted: the result is a post hoc or pairwise comparison whose p
            may be multiplicity-adjusted without saying so. An inconsistent result
            whose reported p is larger than the recomputed p is then UNRESOLVED.

    Returns:
        CheckResult with status CONSISTENT, INCONSISTENT, UNRESOLVED or
        UNASSESSABLE. Details include the recomputed p range per supported
        interpretation, the reported set, `p_form` and, for inconsistencies,
        `crosses_alpha`.
    """
    if mode not in MODES:
        raise ValueError(f"mode must be one of {MODES}")
    both = check_pvalue_both(test, stat, p, comparator, df1, df2, n, tails, adjusted, alpha, df_method,
                             sphericity, possibly_adjusted)
    main, other = both[mode], both["strict" if mode == "lenient" else "lenient"]
    other_key = "strict" if mode == "lenient" else "lenient"
    return CheckResult(main.check, main.status, main.reason, main.details | {other_key: _summary(other)})
