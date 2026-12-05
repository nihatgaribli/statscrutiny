"""CI <-> estimate <-> p consistency (check_ci_pvalue)."""

import pytest

from statscrutiny import Status, check_ci_pvalue

C, I, U, A = Status.CONSISTENT, Status.INCONSISTENT, Status.UNRESOLVED, Status.UNASSESSABLE


def test_textbook_wald_example():
    # difference 2.50, 95% CI 0.50 to 4.50: SE = 2 / 1.96 = 1.020, z = 2.45, p = .014
    r = check_ci_pvalue("2.50", "0.50", "4.50", ".014", same_test=True, distribution="z")
    assert r.status is C
    lo, hi = r.details["recomputed_p"]
    assert lo <= 0.0143 <= hi


def test_recomputed_p_mismatch_is_flagged_only_for_the_same_test():
    assert check_ci_pvalue("2.50", "0.50", "4.50", ".030", same_test=True, distribution="z").status is I
    # without a declared distribution only the direction is checked, and it agrees
    assert check_ci_pvalue("2.50", "0.50", "4.50", ".030", same_test=True).status is C


def test_direction_mismatch_unresolved_unless_same_test():
    # 95% CI excludes 0 but p = .14 reported
    assert check_ci_pvalue("2.5", "0.5", "4.5", ".14").status is U
    assert check_ci_pvalue("2.5", "0.5", "4.5", ".14", same_test=True).status is I
    # CI includes 0 but p < .05 reported
    assert check_ci_pvalue("1.2", "-0.4", "2.8", ".05", comparator="<").status is U
    assert check_ci_pvalue("1.2", "-0.4", "2.8", ".05", comparator="<", same_test=True).status is I


def test_ns_with_ci_excluding_null():
    assert check_ci_pvalue("2.5", "0.5", "4.5", None, comparator="ns", same_test=True).status is I


def test_boundary_ci_limit_at_null_is_not_flagged():
    # lower limit printed 0.00 could be slightly above or below 0: p = .05 is compatible
    assert check_ci_pvalue("1.00", "0.00", "2.00", ".05", same_test=True, distribution="z").status is C


def test_estimate_outside_ci_is_inconsistent_for_any_method():
    r = check_ci_pvalue("5.1", "0.5", "4.5")
    assert r.status is I and "outside" in r.reason
    assert check_ci_pvalue("1.0", "2.0", "1.5").status is I


def test_ratio_scale_uses_logs():
    # OR 1.50 (1.10 to 2.05): log-symmetric, z = 2.55, p = .011
    assert check_ci_pvalue("1.50", "1.10", "2.05", ".011", scale="ratio", same_test=True,
                           distribution="z").status is C
    assert check_ci_pvalue("1.50", "1.10", "2.05", ".20", scale="ratio", same_test=True).status is I
    # the same numbers on the difference scale are not symmetric: p is not recomputed
    r = check_ci_pvalue("1.50", "1.10", "2.05", ".011", same_test=True, distribution="z")
    assert r.details["parts"]["recomputed_p"]["status"] == "unassessable"


def test_t_distribution_needs_df():
    # mean difference 3.0, 95% CI 1.0 to 5.0 with df = 10: SE = 2 / 2.228 = 0.898, t = 3.34, p = .0075
    assert check_ci_pvalue("3.0", "1.0", "5.0", ".008", same_test=True, distribution="t", df="10").status is C
    assert check_ci_pvalue("3.0", "1.0", "5.0", ".001", same_test=True, distribution="t", df="10").status is I
    r = check_ci_pvalue("3.0", "1.0", "5.0", ".008", same_test=True, distribution="t")
    assert r.details["parts"]["recomputed_p"]["status"] == "unassessable"


def test_other_levels():
    # 90% CI excluding 0 implies p < .10, not p < .05
    assert check_ci_pvalue("1.0", "0.1", "1.9", ".07", level="90", same_test=True).status is C
    assert check_ci_pvalue("1.0", "0.1", "1.9", ".12", level="90", same_test=True).status is I


def test_no_p_only_order():
    r = check_ci_pvalue("1.0", "0.1", "1.9")
    assert r.status is C and r.details["parts"]["direction"]["status"] == "unassessable"


@pytest.mark.parametrize("kwargs", [
    dict(estimate="1.5", lower="-0.2", upper="2.0", scale="ratio"),
    dict(estimate="1.5", lower="1.2", upper="2.0", scale="log"),
    dict(estimate="1.5", lower="1.2", upper="2.0", level="100"),
    dict(estimate="x", lower="1.2", upper="2.0"),
    dict(estimate="1.5", lower="1.2", upper="2.0", p=".04", comparator="~"),
])
def test_unassessable(kwargs):
    assert check_ci_pvalue(**kwargs).status is A
