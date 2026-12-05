"""Printed numbers as intervals.

A number printed with d decimals (unit u = 10^-d) is compatible with every true
value that some reasonable reporting convention would print that way:

  * rounding to nearest (half-up, half-even, half-down, half-away-from-zero):
        x in [v - u/2, v + u/2]
  * truncation toward zero (e.g. software that cuts digits):
        v > 0: x in [v, v + u);   v < 0: x in (v - u, v];   v = 0: x in (-u, u)

The returned interval is the union of these, closed at both ends (closing the
open ends only makes checks more lenient, which is the conservative direction
for an audit: we flag only when *every* convention fails).

Ceiling (always rounding up) is not treated as a reasonable convention.

All arithmetic uses exact fractions; printed numbers must be passed as strings
so that trailing zeros ("2.50") keep their meaning.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from fractions import Fraction

_MINUS = str.maketrans({"−": "-", "–": "-", "—": "-", "‐": "-"})
_NUM = re.compile(r"^[+-]?(\d+\.?\d*|\.\d+)$")


@dataclass(frozen=True)
class Interval:
    lo: Fraction
    hi: Fraction

    def __post_init__(self):
        if self.lo > self.hi:
            raise ValueError(f"empty interval [{self.lo}, {self.hi}]")

    def contains(self, x) -> bool:
        x = Fraction(x)
        return self.lo <= x <= self.hi

    def overlaps(self, other: "Interval") -> bool:
        return self.lo <= other.hi and other.lo <= self.hi

    def scale(self, k) -> "Interval":
        k = Fraction(k)
        a, b = self.lo * k, self.hi * k
        return Interval(min(a, b), max(a, b))

    def abs(self) -> "Interval":
        if self.lo >= 0:
            return self
        if self.hi <= 0:
            return Interval(-self.hi, -self.lo)
        return Interval(Fraction(0), max(-self.lo, self.hi))

    def as_floats(self) -> tuple[float, float]:
        return float(self.lo), float(self.hi)


@dataclass(frozen=True)
class Printed:
    """A number as printed in an article."""
    text: str
    value: Fraction
    decimals: int

    @property
    def unit(self) -> Fraction:
        return Fraction(1, 10 ** self.decimals)


def parse_printed(text: str) -> Printed:
    """Parse a printed decimal ('2.35', '-0.40', '.05', '−1.2'). Raises ValueError otherwise."""
    if not isinstance(text, str):
        raise TypeError("printed numbers must be strings (trailing zeros carry information)")
    t = text.strip().translate(_MINUS).replace(" ", "")
    if not _NUM.match(t):
        raise ValueError(f"not a plain decimal number: {text!r}")
    try:
        d = Decimal(t)
    except InvalidOperation as e:  # pragma: no cover - regex already guards
        raise ValueError(text) from e
    decimals = len(t.split(".")[1]) if "." in t else 0
    return Printed(text, Fraction(d), decimals)


def printed_interval(text: str, truncation: bool = True) -> Interval:
    """Interval of true values compatible with the printed number under rounding or truncation.

    With truncation=False only round-to-nearest conventions are allowed ("strict" mode).
    """
    if not truncation:
        return rounding_only_interval(text)
    p = parse_printed(text)
    v, u = p.value, p.unit
    half = u / 2
    if v > 0:
        return Interval(v - half, v + u)
    if v < 0:
        return Interval(v - u, v + half)
    return Interval(-u, u)


def rounding_only_interval(text: str) -> Interval:
    """Interval under round-to-nearest conventions only (used for reporting, not flagging)."""
    p = parse_printed(text)
    half = p.unit / 2
    return Interval(p.value - half, p.value + half)


def exact_int(x) -> int:
    """Parse an exact integer count/sample size (int or digit string)."""
    if isinstance(x, bool):
        raise TypeError("bool is not a count")
    if isinstance(x, int):
        return x
    if isinstance(x, str) and re.fullmatch(r"\d{1,3}(,\d{3})+|\d+", x.strip()):
        return int(x.strip().replace(",", ""))
    raise ValueError(f"not an exact non-negative integer: {x!r}")
