"""Common result type for every deterministic check.

Status meanings (shared by all check families):
  CONSISTENT    the reported numbers can agree under at least one reasonable
                rounding/truncation convention and supported interpretation.
  INCONSISTENT  they disagree under every convention and every interpretation
                the article supports. Only these become candidate flags.
  UNRESOLVED    the numbers disagree under the stated interpretation but agree
                under another plausible one that the article neither confirms
                nor rules out. Reported separately, never counted as an error.
  UNASSESSABLE  the check cannot be applied (missing inputs, adjusted
                statistics, non-integer data, uninformative test, ...). Counted
                as missing coverage, never as consistent.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class Status(str, Enum):
    CONSISTENT = "consistent"
    INCONSISTENT = "inconsistent"
    UNRESOLVED = "unresolved"
    UNASSESSABLE = "unassessable"

    def __str__(self) -> str:  # pragma: no cover - cosmetic
        return self.value


@dataclass(frozen=True)
class CheckResult:
    check: str
    status: Status
    reason: str
    details: dict = field(default_factory=dict)

    @property
    def is_flag(self) -> bool:
        return self.status is Status.INCONSISTENT


def unassessable(check: str, reason: str, **details) -> CheckResult:
    return CheckResult(check, Status.UNASSESSABLE, reason, details)
