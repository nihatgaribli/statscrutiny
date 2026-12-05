from fractions import Fraction as F

import pytest

from statscrutiny.rounding import exact_int, parse_printed, printed_interval, rounding_only_interval


def test_positive_interval_is_rounding_union_truncation():
    iv = printed_interval("2.35")
    assert iv.lo == F("2.345") and iv.hi == F("2.36")


def test_negative_interval_mirrors():
    iv = printed_interval("-2.35")
    assert iv.lo == F("-2.36") and iv.hi == F("-2.345")


def test_zero_and_leading_dot():
    assert printed_interval("0.000").lo == F("-0.001")
    assert printed_interval(".05") == printed_interval("0.05")


def test_trailing_zeros_matter():
    assert printed_interval("2.5").hi - printed_interval("2.5").lo > printed_interval("2.50").hi - printed_interval("2.50").lo


def test_unicode_minus():
    assert parse_printed("−1.20").value == F("-1.2")


def test_rounding_only():
    iv = rounding_only_interval("0.05")
    assert iv.lo == F("0.045") and iv.hi == F("0.055")


@pytest.mark.parametrize("bad", ["", "abc", "1.2.3", "1e5", "1,5"])
def test_rejects_non_numbers(bad):
    with pytest.raises(ValueError):
        parse_printed(bad)


def test_floats_rejected():
    with pytest.raises(TypeError):
        parse_printed(2.5)


def test_exact_int():
    assert exact_int("1,234") == 1234
    assert exact_int(17) == 17
    with pytest.raises(ValueError):
        exact_int("1,5")
    with pytest.raises(ValueError):
        exact_int("12.0")
