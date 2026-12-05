"""Strict (round-to-nearest only) vs lenient (rounding or truncation) p-value checks."""

import itertools

import pytest

from statscrutiny import Status, check_pvalue, check_pvalue_both

C, I, A = Status.CONSISTENT, Status.INCONSISTENT, Status.UNASSESSABLE


def test_both_modes_returned_side_by_side():
    r = check_pvalue("t", "2.20", ".036", df1="28")
    assert r.status is C and r.details["mode"] == "lenient"
    assert r.details["strict"]["status"] == "consistent"
    s = check_pvalue("t", "2.20", ".036", df1="28", mode="strict")
    assert s.details["mode"] == "strict" and s.details["lenient"]["status"] == "consistent"


def test_truncated_p_lenient_only():
    # t(28) = 2.20 -> p = .036; ".03" is .036 truncated: lenient accepts, strict rejects
    both = check_pvalue_both("t", "2.20", ".03", df1="28")
    assert both["lenient"].status is C
    assert both["strict"].status is I and both["strict"].details["crosses_alpha"] is False


def test_0495_printed_04():
    # z = 1.964 -> p = .0495: truncation gives .04, rounding gives .05
    both = check_pvalue_both("z", "1.964", ".04", tails="two")
    assert both["lenient"].status is C and both["strict"].status is I
    both = check_pvalue_both("z", "1.964", ".05", tails="two")
    assert both["lenient"].status is C and both["strict"].status is C


def test_truncated_statistic_lenient_only():
    # chi2(1) printed 3.84 could be a truncated 3.8499 (lenient) but not under rounding:
    # strict stat interval [3.835, 3.845] -> p in [.0499, .0501]; reported p = .049 rounded [.0485, .0495]
    both = check_pvalue_both("chi2", "3.84", ".049", df1="1")
    assert both["lenient"].status is C and both["strict"].status is I


def test_gross_error_in_both_modes():
    both = check_pvalue_both("F", "1.203", ".022", df1="2", df2="56")
    for m in ("lenient", "strict"):
        assert both[m].status is I and both[m].details["crosses_alpha"] is True


def test_strict_p_000():
    both = check_pvalue_both("t", "6.10", ".000", df1="50")
    assert both["strict"].status is C


def test_unassessable_in_both_modes():
    both = check_pvalue_both("t", "2.2", ".04", df1="28", adjusted=True)
    assert both["lenient"].status is A and both["strict"].status is A


def test_bad_mode():
    with pytest.raises(ValueError):
        check_pvalue("t", "2.2", ".04", df1="28", mode="loose")


STATS = ["1.20", "1.96", "2.01", "2.05", "2.20", "2.50", "3.10", "4.93"]
PS = [".01", ".03", ".036", ".04", ".045", ".05", ".06", ".000", ".10"]


@pytest.mark.parametrize("test,df1", [("t", "28"), ("t", "3"), ("z", None), ("chi2", "1")])
def test_strict_never_more_permissive(test, df1):
    for stat, p, comp in itertools.product(STATS, PS, ["=", "<", ">"]):
        if comp != "=" and p == ".000":
            continue
        both = check_pvalue_both(test, stat, p, comparator=comp, df1=df1)
        if both["strict"].status is C:
            assert both["lenient"].status is C, (test, stat, p, comp)
        if both["lenient"].status is I:
            assert both["strict"].status is I, (test, stat, p, comp)
