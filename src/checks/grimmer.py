"""GRIMMER test (Granularity-Related Inconsistency of Means Mapped to Error Repeats).

Anaya, J. (2016). The GRIMMER test: A method for testing the validity of
reported measures of variability. PeerJ Preprints 4:e2400v1.

For integer data y_1..y_n with total T = sum y_i and sum of squares Q = sum y_i^2:
  * T and Q are integers;
  * Q = T (mod 2), because y^2 = y (mod 2) for every integer y;
  * the sample SD is s = sqrt((Q - T^2/n) / (n - 1))  (population SD: divide by n).
A printed (mean, SD) pair is GRIMMER-consistent iff there exist an integer T fitting
the printed mean (GRIM) and an integer Q of the same parity as T whose SD lies in the
printed SD interval (rounding or truncation; see rounding.py). For item-mean scores
with k items, the test is applied to y = k * score. Necessary condition only.

Applicability (otherwise UNASSESSABLE): integer-valued data established, unadjusted
summaries, n >= 2, and a GRIM-consistent mean (a GRIM failure is reported by grim.py).
When the article does not say whether the SD uses n - 1 or n, both are accepted.
"""

from __future__ import annotations

import math
from fractions import Fraction

from .grim import check_grim, grim_candidates
from .result import CheckResult, Status, unassessable
from .rounding import Interval, exact_int, parse_printed, printed_interval

CHECK = "grimmer"


def _q_exists(T: int, n: int, sd_iv: Interval, denom: int) -> int | None:
    """Return an integer Q with Q = T (mod 2) and SD(T, Q) in sd_iv, or None."""
    lo_sd = max(sd_iv.lo, Fraction(0))
    hi_sd = sd_iv.hi
    if hi_sd < 0:
        return None
    base = Fraction(T * T, n)
    q_lo = denom * lo_sd * lo_sd + base
    q_hi = denom * hi_sd * hi_sd + base
    q = math.ceil(q_lo)
    if (q - T) % 2:
        q += 1
    return q if q <= q_hi else None


def check_grimmer(mean: str, sd: str, n, items: int = 1, integer_data: bool = False,
                  adjusted: bool = False, sd_denominator: str | None = None) -> CheckResult:
    """GRIMMER check of a printed mean and SD.

    Args:
        mean, sd: printed values as strings.
        n: number of participants (exact integer).
        items: granularity denominator k (item-mean scores); 1 for integer data.
        integer_data: the article establishes integer (or 1/items) valued data.
        adjusted: adjusted / model-based summaries -> UNASSESSABLE.
        sd_denominator: 'n-1', 'n', or None (unstated: both accepted).
    """
    if not integer_data:
        return unassessable(CHECK, "integer-valued data not established")
    if adjusted:
        return unassessable(CHECK, "adjusted or model-based summary")
    try:
        n = exact_int(n)
        items = exact_int(items)
        parse_printed(sd)
        sd_iv = printed_interval(sd).scale(items)
    except (ValueError, TypeError) as e:
        return unassessable(CHECK, f"invalid input: {e}")
    if n < 2:
        return unassessable(CHECK, "n < 2")
    if parse_printed(sd).value < 0:
        return CheckResult(CHECK, Status.INCONSISTENT, "negative SD", {"sd": sd})
    g = check_grim(mean, n, items, integer_data=True)
    if g.status is Status.INCONSISTENT:
        return unassessable(CHECK, "mean is GRIM-inconsistent; SD not tested separately (see GRIM result)")
    cands = grim_candidates(mean, n, items)
    if len(cands) > 100_000:
        return unassessable(CHECK, "too many candidate totals; test uninformative")
    denoms = {"n-1": [n - 1], "n": [n], None: [n - 1, n]}.get(sd_denominator)
    if denoms is None:
        return unassessable(CHECK, f"unknown sd_denominator {sd_denominator!r}")
    for d in denoms:
        for T in cands:
            q = _q_exists(T, n, sd_iv, d)
            if q is not None:
                return CheckResult(CHECK, Status.CONSISTENT, "integer data can reproduce mean and SD",
                                   {"n": n, "items": items, "T": T, "Q": q, "denominator": d})
    return CheckResult(CHECK, Status.INCONSISTENT,
                       "no integer data set of this size reproduces both the mean and the SD",
                       {"n": n, "items": items, "candidate_totals": cands[:10], "denominators": denoms})
