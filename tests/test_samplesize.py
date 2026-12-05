from statscrutiny import SampleSizeReport as R
from statscrutiny import Status, check_arm_total, compare_sample_sizes

C, I, U, A = Status.CONSISTENT, Status.INCONSISTENT, Status.UNRESOLVED, Status.UNASSESSABLE


def statuses(results):
    return sorted(r.status.value for r in results)


def test_matching_sources_agree():
    res = compare_sample_sizes([
        R("abstract", "intervention", "baseline", "randomised", 60),
        R("consort", "Intervention", "baseline", "randomized", "60"),
        R("table 1", "intervention ", "Baseline", "allocated", 60),
    ])
    assert statuses(res) == ["consistent"]


def test_planted_discrepancy():
    res = compare_sample_sizes([
        R("abstract", "control", "baseline", "randomized", 58),
        R("consort", "control", "baseline", "randomized", 59),
    ])
    assert statuses(res) == ["inconsistent"]


def test_attrition_is_not_an_error():
    res = compare_sample_sizes([
        R("consort", "intervention", "baseline", "randomized", 60),
        R("table 2", "intervention", "week 12", "randomized", 52),
    ])
    assert all(r.status is A for r in res)   # different time points: never compared


def test_different_populations_not_compared():
    res = compare_sample_sizes([
        R("abstract", "intervention", "week 12", "itt", 60),
        R("table 2", "intervention", "week 12", "per-protocol", 51),
        R("consort", "intervention", "week 12", "intention-to-treat", 60),
    ])
    assert statuses(res) == ["consistent", "unassessable"]


def test_missing_keys_are_unassessable():
    res = compare_sample_sizes([
        R("abstract", "intervention", None, "randomized", 60),
        R("consort", "intervention", "baseline", "randomized", 61),
    ])
    assert all(r.status is A for r in res)


def test_arm_total():
    assert check_arm_total([60, 58], 118, all_arms_listed=True).status is C
    assert check_arm_total([60, 62], 120, all_arms_listed=True).status is I   # over-summing
    assert check_arm_total([60, 58], 120, all_arms_listed=True).status is U   # under-summing
    assert check_arm_total([60, 58], 120).status is A
