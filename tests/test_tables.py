"""OR / RR / RD from 2 x 2 tables (check_2x2)."""

import math

import pytest

from statscrutiny import Status, check_2x2

C, I, U, A = Status.CONSISTENT, Status.INCONSISTENT, Status.UNRESOLVED, Status.UNASSESSABLE
T = (20, 30, 10, 40)   # OR = 800/300 = 2.667, RR = 0.4/0.2 = 2.0, RD = 0.2


def woolf(a, b, c, d):
    lo = math.log(a * d / (b * c)); se = math.sqrt(1 / a + 1 / b + 1 / c + 1 / d)
    return math.exp(lo - 1.959964 * se), math.exp(lo + 1.959964 * se)


def test_odds_ratio_and_woolf_ci():
    lo, hi = woolf(*T)
    r = check_2x2(*T, "OR", "2.67", f"{lo:.2f}", f"{hi:.2f}")
    assert r.status is C


def test_odds_ratio_truncated_and_wrong():
    assert check_2x2(*T, "OR", "2.66").status is C          # truncation of 2.666...
    assert check_2x2(*T, "OR", "2.80").status is I


def test_inverted_reference_is_unresolved():
    r = check_2x2(*T, "OR", "0.38")                          # 1 / 2.667 = 0.375
    assert r.status is U and r.details["matched"][0]["orientation"] == "groups swapped"


def test_risk_ratio_and_katz_ci():
    # Katz: se = sqrt(1/20 - 1/50 + 1/10 - 1/50) = 0.3317 -> 2 * exp(+-0.650) = 1.04 to 3.83
    assert check_2x2(*T, "RR", "2.00", "1.04", "3.83").status is C
    assert check_2x2(*T, "RR", "2.0", "1.10", "3.60").status is U          # other CI method?
    assert check_2x2(*T, "RR", "2.0", "1.10", "3.60", ci_method="katz").status is I


def test_risk_difference_points():
    assert check_2x2(*T, "RD", "0.20").status is C
    assert check_2x2(*T, "RD", "20.0", percent=True).status is C
    assert check_2x2(*T, "RD", "25", percent=True).status is I


def test_zero_cell_haldane():
    # a = 0: OR undefined as 0 -> with +0.5 correction OR = (0.5*40.5)/(30.5*10.5) = 0.063
    assert check_2x2(0, 30, 10, 40, "OR", "0.06").status is C
    assert check_2x2(0, 30, 10, 40, "OR", "0.00").status is C          # uncorrected OR = 0


@pytest.mark.parametrize("kwargs", [
    dict(measure="HR", estimate="2.0"),
    dict(measure="OR", estimate="2.67", adjusted=True),
    dict(measure="OR", estimate="2.67", lower="1.1"),
    dict(measure="OR", estimate="2.67", lower="1.1", upper="6.5", ci_method="exact"),
    dict(measure="OR", estimate="abc"),
])
def test_unassessable(kwargs):
    assert check_2x2(*T, **kwargs).status is A


def test_undefined_measure():
    assert check_2x2(0, 0, 10, 40, "RR", "1.0").status is A
