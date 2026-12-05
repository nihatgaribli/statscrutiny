"""p-value checks: textbook critical values, statcheck-style examples, planted errors,
rounding boundaries, inequalities and non-applicable cases."""

import pytest

from statscrutiny import Status, check_pvalue

C, I, U, A = Status.CONSISTENT, Status.INCONSISTENT, Status.UNRESOLVED, Status.UNASSESSABLE


# --- textbook critical values (two-tailed alpha = .05) -------------------------------
@pytest.mark.parametrize("test,stat,df1,df2", [
    ("t", "2.228", "10", None),     # t_.975(10)
    ("t", "2.042", "30", None),     # t_.975(30)
    ("z", "1.96", None, None),
    ("chi2", "3.841", "1", None),
    ("chi2", "5.991", "2", None),
    ("F", "4.17", "1", "30"),       # F_.95(1, 30) = 4.17
    ("F", "3.32", "2", "30"),       # F_.95(2, 30) = 3.32
])
def test_critical_values_give_p_05(test, stat, df1, df2):
    assert check_pvalue(test, stat, ".05", df1=df1, df2=df2, tails="two" if test in "tz" else None).status is C


# --- statcheck-style examples ---------------------------------------------------------
def test_consistent_t():
    # t(28) = 2.20 -> p = .0362 (two-tailed)
    assert check_pvalue("t", "2.20", ".036", df1="28").status is C


def test_negative_t_uses_absolute_value():
    assert check_pvalue("t", "-4.93", ".001", comparator="<", df1="37").status is C


def test_gross_error_F():
    # F(2, 56) = 1.203 gives p = .308; reported p = .022 is a decision error
    r = check_pvalue("F", "1.203", ".022", df1="2", df2="56")
    assert r.status is I and r.details["crosses_alpha"] is True


def test_r_with_df_and_with_n():
    # r(48) = .23 -> t = 1.637, p = .108
    assert check_pvalue("r", ".23", ".11", df1="48").status is C
    assert check_pvalue("r", ".23", ".11", n="50").status is C
    assert check_pvalue("r", ".23", ".01", n="50").status is I


def test_chi2_with_rounded_stat():
    assert check_pvalue("chi2", "3.84", ".05", df1="1").status is C


# --- planted errors ---------------------------------------------------------------------
def test_planted_error_not_crossing_alpha():
    # t(30) = 2.50 -> p = .018; reported .03: wrong, but both significant
    r = check_pvalue("t", "2.50", ".03", df1="30", tails="two")
    assert r.status is I and r.details["crosses_alpha"] is False


def test_planted_error_crossing_alpha():
    r = check_pvalue("t", "1.20", ".01", df1="28")
    assert r.status is I and r.details["crosses_alpha"] is True


def test_nonsignificant_reported_but_significant_recomputed():
    r = check_pvalue("t", "3.50", ".05", comparator=">", df1="40")
    assert r.status is I and r.details["crosses_alpha"] is True


# --- tails ------------------------------------------------------------------------------
def test_unstated_tails_accepts_one_tailed():
    # t(30) = 1.80: two-tailed p = .082, one-tailed p = .041
    r = check_pvalue("t", "1.80", ".04", df1="30")
    assert r.status is C and r.details["interpretations"] == ["one"]


def test_stated_two_tailed_rejects_one_tailed_reading():
    r = check_pvalue("t", "1.80", ".04", df1="30", tails="two")
    assert r.status is I and r.details["crosses_alpha"] is True


def test_one_tailed_ambiguity_blocks_crossing():
    # inconsistent under both readings, but the one-tailed reading is still significant
    r = check_pvalue("t", "1.80", ".01", df1="30")
    assert r.status is I and r.details["crosses_alpha"] is False


def test_less_than_05_counts_as_significant_claim():
    r = check_pvalue("t", "1.20", ".05", comparator="<", df1="28")
    assert r.status is I and r.details["crosses_alpha"] is True


def test_F_and_chi2_ignore_tails():
    assert check_pvalue("F", "4.17", ".025", df1="1", df2="30").status is I


# --- rounding boundaries ---------------------------------------------------------------
def test_0495_reported_as_05():
    # z = 1.964 -> p = .0495
    assert check_pvalue("z", "1.964", ".05", tails="two").status is C


def test_0495_truncated_to_04_is_consistent():
    # .0495 truncated to two decimals prints as .04: accepted (truncation convention)
    assert check_pvalue("z", "1.964", ".04", tails="two").status is C


def test_0495_reported_as_03_is_inconsistent():
    assert check_pvalue("z", "1.964", ".03", tails="two").status is I


def test_0495_less_than_05():
    assert check_pvalue("z", "1.964", ".05", comparator="<", tails="two").status is C


def test_0495_greater_than_05_crosses():
    r = check_pvalue("z", "1.964", ".05", comparator=">", tails="two")
    assert r.status is I and r.details["crosses_alpha"] is True


def test_p_equal_05_is_never_a_crossing():
    # reported p = .05 straddles alpha, so it cannot be called a decision error
    r = check_pvalue("t", "1.00", ".05", df1="30", tails="two")
    assert r.status is I and r.details["crosses_alpha"] is False


def test_spss_p_000():
    assert check_pvalue("t", "6.10", ".000", df1="50").status is C
    assert check_pvalue("t", "1.50", ".000", df1="20").status is I


def test_stat_rounding_rescues_borderline():
    # chi2(1) = 3.8 covers [3.75, 3.9] -> p in [.048, .053]; "p < .05" is possible
    assert check_pvalue("chi2", "3.8", ".05", comparator="<", df1="1").status is C


# --- inequalities -------------------------------------------------------------------------
def test_less_than_001():
    assert check_pvalue("t", "2.10", ".001", comparator="<", df1="30").status is I
    assert check_pvalue("F", "25.3", ".001", comparator="<", df1="1", df2="80").status is C


def test_unicode_comparators_and_ns():
    assert check_pvalue("t", "2.10", ".05", comparator="≤", df1="30").status is C
    assert check_pvalue("t", "0.80", None, comparator="ns", df1="30").status is C
    assert check_pvalue("t", "3.80", None, comparator="ns", df1="30").status is I


# --- df handling ------------------------------------------------------------------------
def test_welch_noninteger_df():
    assert check_pvalue("t", "2.01", ".05", df1="45.3", tails="two").status is C


def test_unresolved_when_only_rounded_df_fits():
    # t(2) = 3.10: p = .090 with df = 2; with a rounded Welch df in [1.5, 2.5], p in [.067, .128]
    r = check_pvalue("t", "3.10", ".07", df1="2", tails="two")
    assert r.status is U


# --- not applicable -------------------------------------------------------------------
@pytest.mark.parametrize("kwargs,why", [
    (dict(test="t", stat="2.2", p=".04", df1="28", adjusted=True), "adjusted"),
    (dict(test="t", stat="2.2", p=".04"), "df"),
    (dict(test="F", stat="4.1", p=".04", df1="2"), "df2"),
    (dict(test="t", stat="2.2", p=None, df1="28"), "no p"),
    (dict(test="H", stat="2.2", p=".04", df1="2"), "unsupported"),
    (dict(test="r", stat="1.20", p=".04", n="30"), "r"),
    (dict(test="t", stat="2.2", p=".04", df1="28", comparator="~"), "comparator"),
])
def test_unassessable(kwargs, why):
    assert check_pvalue(**kwargs).status is A, why


# --- tails, approximate and non-recomputable df, p form -------------------------------
def test_declared_welch_df_makes_rounded_df_consistent():
    # same result as test_unresolved_when_only_rounded_df_fits, but the article says Welch
    r = check_pvalue("t", "3.10", ".07", df1="2", tails="two", df_method="Welch")
    assert r.status is C and r.details["df_approximate"] is True
    assert check_pvalue("t", "3.10", ".07", df1="2", tails="two", df_method="satterthwaite").status is C


def test_approximate_df_still_flags_gross_errors():
    assert check_pvalue("t", "3.10", ".70", df1="20", tails="two", df_method="welch").status is I


@pytest.mark.parametrize("method", ["robust", "permutation", "bootstrap", "mixed", "mixed model", "GEE", "cluster",
                                    "sandwich", "nonparametric"])
def test_nonrecomputable_inference_is_unassessable(method):
    r = check_pvalue("t", "2.20", ".04", df1="28", df_method=method)
    assert r.status is A and "cannot be recomputed" in r.reason


def test_unknown_df_method_is_unassessable():
    assert check_pvalue("t", "2.20", ".04", df1="28", df_method="magic").status is A


def test_standard_df_method_is_default():
    assert check_pvalue("t", "2.20", ".036", df1="28", df_method="standard").status is C


@pytest.mark.parametrize("comparator,p,form", [("=", ".036", "exact"), ("<", ".05", "inequality"),
                                               (">", ".01", "inequality"), ("ns", None, "ns")])
def test_p_form_is_recorded(comparator, p, form):
    r = check_pvalue("t", "2.20" if form != "ns" else "1.20", p, comparator=comparator, df1="28")
    assert r.details["p_form"] == form


@pytest.mark.parametrize("tails", [None, "one", "two"])
def test_F_and_chi2_are_upper_tailed_whatever_tails_says(tails):
    # F(1, 30) = 4.17 -> p = .050 (upper tail); a one-tailed reading (.025) is never offered
    r = check_pvalue("F", "4.17", ".025", df1="1", df2="30", tails=tails)
    assert r.status is I and list(r.details["recomputed"]) == ["upper"]
    r = check_pvalue("chi2", "3.84", ".025", df1="1", tails=tails)
    assert r.status is I and list(r.details["recomputed"]) == ["upper"]


def test_either_tail_only_for_t_z_r():
    for test, kw in (("t", dict(df1="30")), ("z", {}), ("r", dict(df1="30"))):
        r = check_pvalue(test, "2.04" if test != "r" else ".35", ".025", **kw)
        assert set(r.details["recomputed"]) == {"one", "two"}, test


# --- readings suggested by the text (pilot on real articles) -------------------------
def test_sphericity_corrected_F_is_unresolved_only_when_declared():
    # F(2, 108) = 4.70: p = .011 with the printed df; .018 fits a Greenhouse-Geisser epsilon < 1
    assert check_pvalue("F", "4.70", ".018", df1="2", df2="108").status is I
    r = check_pvalue("F", "4.70", ".018", df1="2", df2="108", sphericity=True)
    assert r.status is U and "sphericity" in r.reason


def test_sphericity_does_not_rescue_large_discrepancies_or_df1_of_1():
    # epsilon >= 1/df1 cannot turn p = .108 into .764
    assert check_pvalue("F", "2.269", ".764", df1="2", df2="115", sphericity=True).status is I
    assert check_pvalue("F", "4.70", ".05", df1="1", df2="108", sphericity=True).status is I


def test_posthoc_larger_p_is_unresolved_smaller_p_is_not():
    # t(1491) = 2.93: p = .0034; a reported .01 could be an adjusted p
    assert check_pvalue("t", "2.93", ".01", df1="1491", tails="two", possibly_adjusted=True).status is U
    # an adjusted p is never smaller than the raw p
    assert check_pvalue("t", "1.50", ".01", df1="100", tails="two", possibly_adjusted=True).status is I


def test_p_below_zero_is_inconsistent():
    # "p < 0.000" (seen in the pilot): no p-value can be below 0
    for p in ("0", "0.000", ".000"):
        r = check_pvalue("F", "15.150", p, comparator="<", df1="1", df2="62")
        assert r.status is I and "below 0" in r.reason


# --- numerical enclosure (counterexamples from the round-3 review) --------------------
def test_fractional_df_interior_extremum_is_found():
    # true F = 3.68792096861461 with df (0.9875, 4) gives p = .12721495...; printed F(1.0, 4) = 3.687921,
    # p = .127215 must not be flagged (a 7-point df grid missed the interior maximum)
    assert check_pvalue("F", "3.687921", ".127215", df1="1.0", df2="4").status is C


def test_sphericity_epsilon_between_grid_points():
    # F(3, 6) = 1.311633947 with Greenhouse-Geisser epsilon 0.3416666667 gives p = .37066838
    r = check_pvalue("F", "1.311633947", ".37066838", df1="3", df2="6", sphericity=True)
    assert r.status is U


def test_numerical_tolerance_does_not_hide_real_errors():
    assert check_pvalue("F", "3.687921", ".1300", df1="1.0", df2="4").status is I


def test_tiny_positive_fractional_df_preserves_reported_interval():
    assert check_pvalue("chi2", "1.0000000", "0.000000027989", df1="0.0000001").status is C


@pytest.mark.parametrize("test,dfs", [("F", {"df1": "1", "df2": "10"}), ("chi2", {"df1": "1"})])
def test_negative_upper_tail_statistic_flags_even_when_p_is_one(test, dfs):
    result = check_pvalue(test, "-1.00", "1.00", **dfs)
    assert result.status is I and "negative" in result.reason
