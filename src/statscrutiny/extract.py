"""Find APA-style test results in plain text and check them.

Recognised forms (as in statcheck; Nuijten et al., 2016), with optional spaces,
any minus sign (-, unicode minus, en dash) and any comparator (=, <, >, <=, >=,
unicode signs):

    t(28) = 2.20, p = .036          t(45.3) = -2.01, p < .05
    F(2, 57) = 3.41, p = .040       F(1,30)=4.17; p=.05
    r(48) = .35, p = .013
    chi2(1, N = 120) = 4.20, p = .040    (also chi-square, X2, and the chi letter with 2 or a superscript 2)
    z = 2.45, p = .014              t(28) = 1.20, ns

The p-value must follow the statistic directly, separated only by a comma or
semicolon. Only the number of tails and p-value adjustment are read from the
surrounding sentence: "one-tailed" / "one-sided" sets tails='one';
"two-tailed" / "two-sided" sets tails='two'; "Bonferroni", "Holm", "corrected",
"adjusted", "FDR", "Tukey", "Sidak" mark the p-value as adjusted (UNASSESSABLE).
Estimates with confidence intervals, as usually reported in medical journals, are
also recognised when a measure is named (OR, RR, HR, IRR, odds/risk/hazard/rate
ratio, relative risk; RD, MD, SMD, risk/mean difference, difference, beta):

    OR 1.50 (95% CI 1.10-2.05), P = .011      HR, 0.75; 95% CI, 0.60 to 0.94; P = 0.01
    the odds ratio was 2.10 (95% CI 0.95-4.60)
    mean difference -2.3 (95% CI -4.1 to -0.5; P = 0.01)
    beta = 0.25, 95% CI [0.10, 0.40], p = .001

Ratios are checked on the log scale, the others on the difference scale
(check_ci_pvalue). The p-value is optional.

Results that do not fit these forms are not extracted: statscrutiny does not
guess.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass

from .ci import check_ci_pvalue
from .pvalues import check_pvalue
from .result import CheckResult

_MINUS = str.maketrans({"−": "-", "–": "-", "—": "-", "‐": "-", "‑": "-"})
_NUM = r"-?\s?(?:\d+(?:\.\d+)?|\.\d+)"
_DF = r"\d+(?:\.\d+)?"
_HEAD = {
    "t": rf"(?<![A-Za-z])t\s*\(\s*(?P<df1>{_DF})\s*\)",
    "F": rf"(?<![A-Za-z])F\s*\(\s*(?P<df1>{_DF})\s*,\s*(?P<df2>{_DF})\s*\)",
    "r": rf"(?<![A-Za-z])r\s*\(\s*(?P<df1>\d+)\s*\)",
    "chi2": rf"(?:χ|Χ|[Cc]hi|X)\s*-?\s*(?:2|²|\^2|square[d]?)\s*"
            rf"\(\s*(?P<df1>{_DF})\s*(?:,\s*[Nn]\s*=\s*(?P<n>\d[\d,]*)\s*)?\)",
    "z": r"(?<![A-Za-z])[zZ]",
}
_STAT = rf"\s*=\s*(?P<stat>{_NUM})"
_P = (r"\s*[,;]?\s*(?:(?:[pP]\s*(?P<comp><=|>=|=|<|>|≤|≥)\s*(?P<p>\d*\.\d+|[01](?![\d.])))"
      r"|(?P<ns>n\.\s?s\.|ns\b))")
_PATTERNS = {k: re.compile(h + _STAT + _P) for k, h in _HEAD.items()}
_RATIO = ("aOR", "aRR", "aHR", "OR", "RR", "HR", "IRR", "odds ratio", "risk ratio", "relative risk",
          "hazard ratio", "incidence rate ratio", "rate ratio")
_DIFF = ("RD", "MD", "SMD", "risk difference", "mean difference", "difference", "beta", "\u03b2")
_ABBR = [m for m in _RATIO + _DIFF if m.isupper() or m.startswith("a") and m[1:].isupper() or m == "\u03b2"]
_WORDS = [m for m in _RATIO + _DIFF if m not in _ABBR]
# abbreviations are case-sensitive (so the English word "or" is not an odds ratio); words are not
_MEAS = ("|".join(re.escape(m) for m in sorted(_ABBR, key=len, reverse=True)) + "|(?i:"
         + "|".join(re.escape(m) for m in sorted(_WORDS, key=len, reverse=True)) + ")")
_CINUM = r"-?(?:\d+(?:\.\d+)?|\.\d+)"
_CI_PATTERN = re.compile(
    rf"(?<![A-Za-z])(?P<measure>{_MEAS})(?![A-Za-z])(?:\s+(?:was|were|is|of))?\s*(?:\(\s*)?[,:=]?\s*"
    rf"(?P<est>{_CINUM})\s*"
    rf"[,;(\[]?\s*(?P<level>\d{{2}}(?:\.\d+)?)\s?%\s*(?:CI|CrI|(?i:confidence interval))\s*[,:=]?\s*[\[(]?\s*"
    rf"(?P<lo>{_CINUM})\s*(?:to|-|,|;)\s*(?P<hi>{_CINUM})\s*[\])]?"
    rf"(?:\s*[,;)]?\s*[pP]\s*(?P<comp><=|>=|=|<|>|\u2264|\u2265)\s*(?P<p>\d*\.\d+|[01](?![\d.])))?")
_ONE = re.compile(r"one[- ]?(?:tailed|sided)|directional", re.I)
_TWO = re.compile(r"two[- ]?(?:tailed|sided)", re.I)
# a sphericity *correction* (not merely the word: "sphericity was satisfied" applies no correction)
_SPHERICITY = re.compile(r"greenhouse|huynh|sphericity[- ]correct|epsilon[- ]correct"
                         r"|correct\w*\s+(?:for\s+)?(?:(?:the|a|any|violations?|of|non-?)\s*)*sphericity", re.I)
# a negated sphericity correction ("no Greenhouse-Geisser correction", "the Huynh-Feldt correction was not
# applied", "without a sphericity correction"); negating other corrections in the same clause does not count
_SPH_TERM = r"(?:greenhouse[- ]?geisser|huynh[- ]?feldt|sphericity|epsilon)"
_NEGATED_SPHERICITY = re.compile(
    rf"\bno\s+(?:\w+\s+){{0,3}}?{_SPH_TERM}[^.;,]{{0,30}}\bcorrections?\b"
    rf"|{_SPH_TERM}[^.;,]{{0,30}}\bcorrections?\s+(?:was|were)\s+not\s+(?:used|applied|performed|required|needed)"
    rf"|\bwithout\s+(?:a\s+|any\s+)?{_SPH_TERM}[^.;,]{{0,30}}\bcorrections?\b",
    re.I,
)
_POSTHOC = re.compile(r"post[- ]?hoc|pairwise", re.I)
_ADJ = re.compile(r"bonferroni|holm|corrected|adjusted|\bfdr\b|false discovery|tukey|[sš]id[aá]k|scheff", re.I)


@dataclass(frozen=True)
class ReportedResult:
    """One test result found in text. Numbers are kept as printed strings."""
    test: str
    stat: str
    p: str | None
    comparator: str
    df1: str | None = None
    df2: str | None = None
    n: str | None = None
    tails: str | None = None
    adjusted: bool = False
    text: str = ""
    start: int = 0
    end: int = 0

    def as_dict(self) -> dict:
        return asdict(self)


_BOUNDARY = re.compile(r"[.!?](?=\s)|\n")
_ABBREV = {"e.g", "i.e", "al", "vs", "cf", "approx", "fig", "figs", "no", "eq", "ref", "resp", "n.s", "dr", "etc"}


def _boundaries(text: str) -> list[int]:
    """Positions just after each sentence end (period, ! or ? before whitespace, or newline)."""
    out = []
    for m in _BOUNDARY.finditer(text):
        if m.group() == ".":
            word = re.search(r"([A-Za-z.]+)$", text[max(0, m.start() - 10):m.start()])
            if word and word.group(1).lower().strip(".") in _ABBREV:
                continue
        out.append(m.end())
    return out


def _sentence(text: str, start: int, end: int, bounds: list[int]) -> str:
    left = max((b for b in bounds if b <= start), default=0)
    right = min((b for b in bounds if b > end), default=len(text))
    return text[left:right]


def extract_results(text: str) -> list[ReportedResult]:
    """Return every recognised test result in `text`, in order of appearance."""
    norm = text.translate(_MINUS)              # one-to-one replacement: offsets stay valid
    bounds = _boundaries(norm)
    found: list[ReportedResult] = []
    for test, pat in _PATTERNS.items():
        for m in pat.finditer(norm):
            g = m.groupdict()
            sent = _sentence(norm, m.start(), m.end(), bounds)
            tails = "one" if _ONE.search(sent) else ("two" if _TWO.search(sent) else None)
            if g.get("ns"):
                comp, p = "ns", None
            else:
                comp, p = g["comp"], g["p"]
            found.append(ReportedResult(
                test=test, stat=g["stat"].replace(" ", ""), p=p, comparator=comp,
                df1=g.get("df1"), df2=g.get("df2"), n=(g.get("n") or None) and g["n"].replace(",", ""),
                tails=tails if test in ("t", "z", "r") else None, adjusted=bool(_ADJ.search(sent)),
                text=text[m.start():m.end()], start=m.start(), end=m.end()))
    found.sort(key=lambda r: r.start)
    return found


@dataclass(frozen=True)
class ReportedCI:
    """An estimate with a confidence interval (and optional p) found in text, as printed."""
    measure: str
    scale: str
    estimate: str
    lower: str
    upper: str
    level: str
    p: str | None = None
    comparator: str = "="
    text: str = ""
    start: int = 0
    end: int = 0

    def as_dict(self) -> dict:
        return asdict(self)


def extract_ci_results(text: str) -> list[ReportedCI]:
    """Return every named estimate with a confidence interval in `text`, in order of appearance."""
    norm = text.translate(_MINUS)
    ratio = {m.lower() for m in _RATIO}
    out = []
    for m in _CI_PATTERN.finditer(norm):
        g = m.groupdict()
        measure = g["measure"]
        start, end = m.start(), m.end()
        while end > start and norm[end - 1] in ")]" and                 norm.count("(", start, end) + norm.count("[", start, end) < norm.count(")", start, end) +                 norm.count("]", start, end):
            end -= 1                               # do not include a closing bracket opened before the match
        out.append(ReportedCI(
            measure=measure, scale="ratio" if measure.lower() in ratio else "difference",
            estimate=g["est"], lower=g["lo"], upper=g["hi"], level=g["level"],
            p=g.get("p"), comparator=g.get("comp") or "=",
            text=text[start:end].rstrip(), start=start, end=end))
    return out


def check_text(text: str, alpha: float = 0.05, mode: str = "lenient", tails: str | None = None,
               ci_same_test: bool = False, ci_distribution: str | None = None,
               context_readings: bool = True) -> list[tuple]:
    """Extract every recognised result from `text` and check it.

    Test results (t, F, r, chi2, z) are checked with check_pvalue; estimates with
    confidence intervals with check_ci_pvalue.

    Args:
        text: plain text (e.g. an article converted from PDF or HTML).
        alpha: significance level for the `crosses_alpha` flag.
        mode: 'lenient' (rounding or truncation) or 'strict' (round-to-nearest).
        tails: override the number of tails for every t, z and r result
            ('one' or 'two'); None keeps what the sentence says (unstated: both
            accepted).
        ci_same_test: declare that every CI and its p-value come from the same
            Wald-type test (otherwise a CI/p disagreement is UNRESOLVED).
        ci_distribution: 'z' to also recompute p from each CI (needs ci_same_test).
        context_readings: use readings suggested by the text: if the document
            mentions a sphericity correction (Greenhouse-Geisser, Huynh-Feldt,
            "corrected for sphericity"; not "sphericity was satisfied"), F
            tests may carry corrected p-values; in sentences with "post hoc" or
            "pairwise", p-values may be adjusted. Such fits are UNRESOLVED.

    Returns:
        (found, CheckResult) pairs in order of appearance; `found` is a
        ReportedResult or a ReportedCI.
    """
    out = []
    norm = text.translate(_MINUS)
    bounds = _boundaries(norm)
    sphericity = context_readings and any(
        _SPHERICITY.search(clause) and not _NEGATED_SPHERICITY.search(clause)
        for clause in re.split(r"[!?;\n]|\.(?!\d)", norm)   # a decimal point does not end a clause
    )
    for r in extract_results(text):
        t = tails if (tails is not None and r.test in ("t", "z", "r")) else r.tails
        posthoc = context_readings and bool(_POSTHOC.search(_sentence(norm, r.start, r.end, bounds)))
        res = check_pvalue(r.test, r.stat, r.p, r.comparator, r.df1, r.df2, r.n, tails=t,
                           adjusted=r.adjusted, alpha=alpha, mode=mode, sphericity=sphericity,
                           possibly_adjusted=posthoc)
        out.append((r, res))
    for c in extract_ci_results(text):
        res = check_ci_pvalue(c.estimate, c.lower, c.upper, c.p, c.comparator, level=c.level, scale=c.scale,
                              same_test=ci_same_test, distribution=ci_distribution)
        out.append((c, res))
    out.sort(key=lambda pair: pair[0].start)
    return out
