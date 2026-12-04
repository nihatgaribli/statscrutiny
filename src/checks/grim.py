"""GRIM test (Granularity-Related Inconsistency of Means).

Brown, N. J. L., & Heathers, J. A. J. (2017). The GRIM test: A simple technique
detects numerous anomalies in the reporting of results in psychology. Social
Psychological and Personality Science, 8(4), 363-369 (preprint 2016).

If each of n participants contributes a value that is a multiple of 1/k (k = 1
for integer responses; k = number of items when the score is an item mean), the
true mean is T / (n*k) for some integer T. A printed mean is GRIM-consistent iff
some integer T gives a mean inside the printed interval (rounding or truncation;
see rounding.py). This is a necessary condition only: passing GRIM proves nothing.

Applicability (otherwise UNASSESSABLE):
  * the article establishes integer-valued (or 1/k-granular) data,
  * the mean is an unadjusted summary (not model-estimated, imputed, weighted),
  * the test is informative: n*k < 10^decimals (else every mean is possible).
"""

from __future__ import annotations

import math

from .result import CheckResult, Status, unassessable
from .rounding import exact_int, parse_printed, printed_interval

CHECK = "grim"


def grim_candidates(mean: str, n: int, items: int = 1) -> list[int]:
    """Integer totals T (in units of 1/items) whose mean T/(n*items) fits the printed mean."""
    iv = printed_interval(mean).scale(n * items)
    return list(range(math.ceil(iv.lo), math.floor(iv.hi) + 1))


def check_grim(mean: str, n, items: int = 1, integer_data: bool = False,
               adjusted: bool = False) -> CheckResult:
    """GRIM check of one printed mean.

    Args:
        mean: printed mean, as a string.
        n: number of participants the mean is based on (exact integer).
        items: granularity denominator k (number of integer-scored items averaged per
            participant); 1 for integer data.
        integer_data: must be True: the article establishes the data are integer
            (or 1/items) valued.
        adjusted: True for adjusted / model-based / imputed means.
    """
    if not integer_data:
        return unassessable(CHECK, "integer-valued data not established")
    if adjusted:
        return unassessable(CHECK, "adjusted or model-based mean")
    try:
        n = exact_int(n)
        items = exact_int(items)
        p = parse_printed(mean)
    except (ValueError, TypeError) as e:
        return unassessable(CHECK, f"invalid input: {e}")
    if n <= 0 or items <= 0:
        return unassessable(CHECK, "n and items must be positive")
    if n * items >= 10 ** p.decimals:
        return unassessable(CHECK, "GRIM uninformative: n*items >= 10^decimals",
                            n=n, items=items, decimals=p.decimals)
    cands = grim_candidates(mean, n, items)
    details = {"n": n, "items": items, "decimals": p.decimals, "candidate_totals": cands[:10]}
    if cands:
        return CheckResult(CHECK, Status.CONSISTENT, "some integer total reproduces the printed mean", details)
    return CheckResult(CHECK, Status.INCONSISTENT,
                       "no integer total reproduces the printed mean under any rounding convention", details)
