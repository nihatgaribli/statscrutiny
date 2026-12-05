"""The public API: everything advertised in __all__ exists and returns CheckResult."""

import statscrutiny as sc
from statscrutiny import CheckResult, Status


def test_all_exports_exist():
    for name in sc.__all__:
        assert hasattr(sc, name), name
    assert sc.__version__ == "0.3.0"


def test_every_check_returns_a_checkresult():
    results = [
        sc.check_pvalue("t", "2.20", ".036", df1="28"),
        sc.check_grim("3.48", 25, integer_data=True),
        sc.check_grimmer("3.48", "1.12", 25, integer_data=True),
        sc.check_percentage(23, 64, "35.9"),
        sc.check_percentage_granularity("35.9", 64),
        sc.check_count_sum([1, 2], 3, mutually_exclusive=True),
        sc.check_percentage_sum(["50", "50"], mutually_exclusive=True),
        sc.check_arm_total([1, 2], 3, all_arms_listed=True),
        sc.check_ci_pvalue("2.5", "0.5", "4.5", ".014"),
        sc.check_2x2(20, 30, 10, 40, "OR", "2.67"),
    ]
    for r in results:
        assert isinstance(r, CheckResult) and isinstance(r.status, Status)
    assert all(isinstance(r, CheckResult) for r in sc.compare_sample_sizes([]))


def test_unassessable_is_never_a_flag():
    r = sc.check_grim("3.48", 25)              # integer data not declared
    assert r.status is Status.UNASSESSABLE and not r.is_flag
