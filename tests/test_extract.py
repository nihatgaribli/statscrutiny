"""APA-style text extraction (extract_results, check_text)."""

import pytest

from statscrutiny import Status, check_text, extract_results


@pytest.mark.parametrize("text,expected", [
    ("t(28) = 2.20, p = .036", dict(test="t", df1="28", stat="2.20", comparator="=", p=".036")),
    ("t (45.3) = \u22122.01, p < .05", dict(test="t", df1="45.3", stat="-2.01", comparator="<", p=".05")),
    ("F(2, 57) = 3.41, p = .040", dict(test="F", df1="2", df2="57", stat="3.41", p=".040")),
    ("F(1,30)=4.17;p=.05", dict(test="F", df1="1", df2="30", stat="4.17", p=".05")),
    ("r(48) = -.35, p = .013", dict(test="r", df1="48", stat="-.35", p=".013")),
    ("\u03c72(1, N = 1,120) = 4.20, p = .040", dict(test="chi2", df1="1", n="1120", stat="4.20")),
    ("\u03c7\u00b2(2) = 0.81, p = .66", dict(test="chi2", df1="2", stat="0.81", p=".66")),
    ("chi-square(3) = 10.2, p < .05", dict(test="chi2", df1="3", stat="10.2", comparator="<")),
    ("X2(3)=10.2, p<.05", dict(test="chi2", df1="3", stat="10.2", comparator="<")),
    ("Z = 2.45, p = .014", dict(test="z", stat="2.45", p=".014")),
    ("t(30) = 1.20, ns", dict(test="t", comparator="ns", p=None)),
    ("t(30) = 1.20, n.s.", dict(test="t", comparator="ns", p=None)),
    ("t(30) = 2.80, p \u2264 .01", dict(test="t", comparator="\u2264", p=".01")),
])
def test_formats(text, expected):
    rs = extract_results(f"We found that {text}. Next sentence.")
    assert len(rs) == 1
    for k, v in expected.items():
        assert getattr(rs[0], k) == v, k


def test_offsets_point_to_original_text():
    text = "Before. t(28) = \u22122.20, p = .036 after."
    r = extract_results(text)[0]
    assert text[r.start:r.end] == r.text == "t(28) = \u22122.20, p = .036"


def test_not_extracted():
    # p not directly after the statistic, missing df, other statistics
    for text in ("t(28) = 2.20, d = 0.8, p = .036", "t = 2.20, p = .03", "Q(2) = 3.1, p = .2",
                 "at(28) = 2.20, p = .03", "M = 2.2, SD = 1.1"):
        assert extract_results(text) == [], text


def test_tails_and_adjustment_from_the_same_sentence_only():
    text = ("A one-tailed test gave t(20) = 2.10, p = .02. Then z = 2.45, p = .014. "
            "Bonferroni-corrected, t(40) = 2.80, p = .03. Finally, e.g. two-sided r(30) = .40, p = .03.")
    rs = extract_results(text)
    assert [(r.test, r.tails, r.adjusted) for r in rs] == [("t", "one", False), ("z", None, False),
                                                          ("t", None, True), ("r", "two", False)]


def test_check_text_end_to_end():
    text = "t(28) = 2.20, p = .036. F(2, 57) = 3.41, p = .40. Bonferroni: t(40) = 2.8, p = .03."
    statuses = [res.status for _, res in check_text(text)]
    assert statuses == [Status.CONSISTENT, Status.INCONSISTENT, Status.UNASSESSABLE]


def test_check_text_tails_override():
    # t(20) = 2.10: two-tailed p = .049, one-tailed .024
    text = "t(20) = 2.10, p = .024"
    assert check_text(text)[0][1].status is Status.CONSISTENT
    assert check_text(text, tails="two")[0][1].status is Status.INCONSISTENT


def test_check_text_strict_mode():
    # t(28) = 2.20 -> p = .0362; truncated to .03 fits only the lenient mode
    text = "t(28) = 2.20, p = .03"
    assert check_text(text, tails="two")[0][1].status is Status.CONSISTENT
    assert check_text(text, tails="two", mode="strict")[0][1].status is Status.INCONSISTENT


# --- estimates with confidence intervals (medical reporting style) -------------------
from statscrutiny import extract_ci_results  # noqa: E402


@pytest.mark.parametrize("text,expected", [
    ("OR 1.50 (95% CI 1.10\u20132.05), P = .011",
     dict(measure="OR", scale="ratio", estimate="1.50", lower="1.10", upper="2.05", level="95", p=".011")),
    ("HR, 0.75; 95% CI, 0.60 to 0.94; P = 0.01",
     dict(measure="HR", scale="ratio", estimate="0.75", lower="0.60", upper="0.94", p="0.01")),
    ("mean difference \u22122.3 (95% CI \u22124.1 to \u22120.5; P = 0.01)",
     dict(scale="difference", estimate="-2.3", lower="-4.1", upper="-0.5")),
    ("\u03b2 = 0.25, 95% CI [0.10, 0.40], p = .001", dict(scale="difference", lower="0.10", upper="0.40")),
    ("adjusted odds ratio 2.10 (95% CI 0.95-4.60; P<0.05)",
     dict(measure="odds ratio", scale="ratio", comparator="<", p="0.05")),
    ("RR = 1.2 (90% CI 1.0-1.5)", dict(level="90", p=None)),
    ("MD -1.5 (95% CI -2.9--0.1)", dict(estimate="-1.5", lower="-2.9", upper="-0.1")),
])
def test_ci_formats(text, expected):
    rs = extract_ci_results(f"In the trial, {text}. Next sentence.")
    assert len(rs) == 1
    for k, v in expected.items():
        assert getattr(rs[0], k) == v, k


def test_ci_needs_a_named_measure():
    assert extract_ci_results("Group B 2.5 (95% CI 0.5 to 4.5).") == []
    assert extract_ci_results("The ORANGE 1.5 (95% CI 1.1-2.0).") == []


def test_ci_offsets_point_to_original_text():
    text = "Mortality fell (HR, 0.75; 95% CI, 0.60 to 0.94; P = 0.01)."
    c = extract_ci_results(text)[0]
    assert text[c.start:c.end] == c.text


def test_check_text_includes_ci_results_in_order():
    text = ("t(28) = 2.20, p = .036. The odds ratio was 1.50 (95% CI 1.10-2.05; P = .30). "
            "OR 0.80 (95% CI 0.85-1.20).")
    res = check_text(text)
    assert [type(f).__name__ for f, _ in res] == ["ReportedResult", "ReportedCI", "ReportedCI"]
    assert [r.status for _, r in res] == [Status.CONSISTENT, Status.UNRESOLVED, Status.INCONSISTENT]
    # declared same Wald test: the CI excludes 1 but p = .30 -> inconsistent
    assert check_text(text, ci_same_test=True)[1][1].status is Status.INCONSISTENT


def test_check_text_ci_recomputed_p():
    text = "OR 1.50 (95% CI 1.10-2.05), P = .011."
    r = check_text(text, ci_same_test=True, ci_distribution="z")[0][1]
    assert r.status is Status.CONSISTENT and "recomputed_p" in r.details


def test_english_or_is_not_an_odds_ratio():
    assert extract_ci_results("a gain of 3 or 2.5 (95% CI 0.5 to 4.5) points") == []
    assert extract_ci_results("Odds Ratio 1.5 (95% CI 1.1-2.0)")[0].scale == "ratio"


def test_context_readings_in_check_text():
    text = ("Greenhouse-Geisser corrections were applied where sphericity was violated. "
            "There was a main effect, F(2, 108) = 4.70, p = .018. "
            "Post hoc comparisons showed a difference, t(1491) = 2.93, p = .01.")
    statuses = [r.status for _, r in check_text(text)]
    assert statuses == [Status.UNRESOLVED, Status.UNRESOLVED]
    off = [r.status for _, r in check_text(text, context_readings=False)]
    assert off == [Status.INCONSISTENT, Status.INCONSISTENT]


@pytest.mark.parametrize("sentence,expected", [
    ("Greenhouse-Geisser corrections were applied.", Status.UNRESOLVED),
    ("Huynh-Feldt corrected values are reported.", Status.UNRESOLVED),
    ("Degrees of freedom were corrected for violations of sphericity.", Status.UNRESOLVED),
    ("Sphericity was satisfied.", Status.INCONSISTENT),
    ("No Greenhouse-Geisser correction was used.", Status.INCONSISTENT),
    ("Greenhouse-Geisser correction was not applied.", Status.INCONSISTENT),
    ("Mauchly's test showed that sphericity was not violated.", Status.INCONSISTENT),
])
def test_sphericity_cue_requires_a_correction(sentence, expected):
    text = sentence + " There was a main effect, F(2, 108) = 4.70, p = .018."
    assert check_text(text)[0][1].status is expected


@pytest.mark.parametrize("sentence,expected", [
    ("Greenhouse-Geisser corrections were applied where needed, and no further corrections were made.",
     Status.UNRESOLVED),
    ("No correction for multiple comparisons was used; Greenhouse-Geisser corrected values are reported.",
     Status.UNRESOLVED),
    ("Analyses were run without a Greenhouse-Geisser correction.", Status.INCONSISTENT),
    ("The Huynh-Feldt correction was not applied.", Status.INCONSISTENT),
    ("Greenhouse-Geisser corrections (epsilon = 0.84) were applied.", Status.UNRESOLVED),
])
def test_sphericity_negation_is_specific(sentence, expected):
    text = sentence + " There was a main effect, F(2, 108) = 4.70, p = .018."
    assert check_text(text)[0][1].status is expected
