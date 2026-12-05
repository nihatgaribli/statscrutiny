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
