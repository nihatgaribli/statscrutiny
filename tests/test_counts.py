from statscrutiny import (Status, check_count_sum, check_percentage, check_percentage_granularity,
                    check_percentage_sum)

C, I, U, A = Status.CONSISTENT, Status.INCONSISTENT, Status.UNRESOLVED, Status.UNASSESSABLE


def test_percentage_consistent():
    assert check_percentage(23, 64, "35.9").status is C       # 35.9375
    assert check_percentage(23, 64, "36").status is C
    assert check_percentage(23, 64, "35.93").status is C      # truncation


def test_percentage_planted_error():
    assert check_percentage(23, 64, "39.1").status is I


def test_percentage_rounding_boundary():
    # 1/8 = 12.5% exactly: 12% (half-even or truncation) and 13% (half-up) both accepted
    assert check_percentage(1, 8, "12").status is C
    assert check_percentage(1, 8, "13").status is C
    assert check_percentage(1, 8, "14").status is I


def test_percentage_alternative_denominator_is_unresolved():
    # 30/80 = 37.5%, 30/75 = 40.0%: the printed 40.0% fits only the analysed denominator
    r = check_percentage(30, 80, "40.0", alt_denominators=[75])
    assert r.status is U and r.details["fits"] == [75]


def test_count_exceeds_denominator():
    assert check_percentage(81, 80, "100").status is I


def test_percentage_not_applicable():
    assert check_percentage(3, 0, "10").status is A
    assert check_percentage("3.5", 10, "35").status is A


def test_percentage_granularity():
    assert check_percentage_granularity("45.3", 64).status is C   # 29/64 = 45.31
    assert check_percentage_granularity("45.0", 64).status is I   # 28/64 = 43.75, 29/64 = 45.31
    assert check_percentage_granularity("50", 7).status is I      # 3/7 = 42.9, 4/7 = 57.1
    assert check_percentage_granularity("50", 0).status is A


def test_count_sum():
    assert check_count_sum([20, 15, 5], 40, exhaustive=True, mutually_exclusive=True).status is C
    assert check_count_sum([20, 15, 6], 40, exhaustive=True, mutually_exclusive=True).status is I


def test_count_sum_under_summing_is_unresolved():
    # a missing / declined category that is not reported explains a shortfall
    r = check_count_sum([20, 15, 4], 40, exhaustive=True, mutually_exclusive=True)
    assert r.status is U and r.details["sum"] == 39
    assert check_count_sum([20, 15, 4], 40, mutually_exclusive=True).status is U


def test_count_sum_over_summing_needs_only_mutual_exclusivity():
    assert check_count_sum([20, 15, 6], 40, mutually_exclusive=True).status is I


def test_sum_requires_mutually_exclusive_categories():
    # e.g. comorbidities (multi-select) legitimately add up to more than n
    assert check_count_sum([20, 15, 6], 40, exhaustive=True).status is A
    assert check_count_sum([20, 15, 6], 40).status is A
    assert check_percentage_sum(["50", "30"]).status is A
    assert check_percentage_sum(["60", "50"], exhaustive=True).status is A


def test_percentage_sum_rounding():
    # three equal thirds print as 33.3 each: the intervals reach 100
    assert check_percentage_sum(["33.3", "33.3", "33.3"], exhaustive=True, mutually_exclusive=True).status is C
    assert check_percentage_sum(["33", "33", "33"], exhaustive=True, mutually_exclusive=True).status is C
    assert check_percentage_sum(["60.2", "40.1"], exhaustive=True, mutually_exclusive=True).status is I
    # under-summing: an unreported category could account for the remaining 10%
    assert check_percentage_sum(["40", "30", "20"], exhaustive=True, mutually_exclusive=True).status is U
    # 33.4 + 33.4 + 33.4: the smallest compatible values (33.35 each) still exceed 100
    assert check_percentage_sum(["33.4", "33.4", "33.4"], mutually_exclusive=True).status is I
