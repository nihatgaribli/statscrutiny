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
Results that do not fit these forms are not extracted: statscrutiny does not
guess.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass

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
_ONE = re.compile(r"one[- ]?(?:tailed|sided)|directional", re.I)
_TWO = re.compile(r"two[- ]?(?:tailed|sided)", re.I)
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


def check_text(text: str, alpha: float = 0.05, mode: str = "lenient",
               tails: str | None = None) -> list[tuple[ReportedResult, CheckResult]]:
    """Extract every APA-style result from `text` and check its p-value.

    Args:
        text: plain text (e.g. an article converted from PDF or HTML).
        alpha: significance level for the `crosses_alpha` flag.
        mode: 'lenient' (rounding or truncation) or 'strict' (round-to-nearest).
        tails: override the number of tails for every t, z and r result
            ('one' or 'two'); None keeps what the sentence says (unstated: both
            accepted).
    """
    out = []
    for r in extract_results(text):
        t = tails if (tails is not None and r.test in ("t", "z", "r")) else r.tails
        res = check_pvalue(r.test, r.stat, r.p, r.comparator, r.df1, r.df2, r.n, tails=t,
                           adjusted=r.adjusted, alpha=alpha, mode=mode)
        out.append((r, res))
    return out
