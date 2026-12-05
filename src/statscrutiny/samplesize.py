"""Sample sizes across abstract, CONSORT diagram and results tables.

Rules (CONSORT 2010 statement, Schulz et al., BMJ 2010;340:c332, defines the
flow stages: enrolled/assessed, randomised (allocated), followed up, analysed):

* A sample size is only compared with another one that refers to the SAME arm,
  the SAME time point and the SAME analysis population. Different time points
  (attrition) and different populations (ITT vs per-protocol vs completers) are
  never compared, so attrition is never an error.
* Reports that lack the arm, time point or population cannot be matched and are
  returned as UNASSESSABLE (missing coverage).
* A matched group with one report only is UNASSESSABLE (nothing to compare).
* check_arm_total: per-arm n against the total for the same time point and
  population, only when the listed arms are all the arms of the trial. As for
  category sums, only over-summing is an error; arms adding up to less than the
  total are UNRESOLVED (e.g. participants randomised but not allocated).
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from .result import CheckResult, Status, unassessable
from .rounding import exact_int

CHECK = "sample_size"

_POP = {
    "randomized": "randomized", "randomised": "randomized", "allocated": "randomized",
    "itt": "itt", "intention-to-treat": "itt", "intention to treat": "itt", "intent-to-treat": "itt",
    "mitt": "mitt", "modified itt": "mitt", "modified intention-to-treat": "mitt",
    "per-protocol": "per_protocol", "per protocol": "per_protocol", "pp": "per_protocol",
    "completers": "completers", "completer": "completers",
    "analyzed": "analyzed", "analysed": "analyzed",
    "safety": "safety", "enrolled": "enrolled", "screened": "screened",
}


def _norm(s: str | None) -> str | None:
    if s is None:
        return None
    s = " ".join(str(s).strip().lower().split())
    return s or None


def norm_population(p: str | None) -> str | None:
    p = _norm(p)
    return _POP.get(p, p) if p else None


@dataclass(frozen=True)
class SampleSizeReport:
    source: str              # e.g. 'abstract', 'consort', 'table 1', 'table 2'
    arm: str | None          # e.g. 'intervention', 'control', 'total'
    timepoint: str | None    # e.g. 'baseline', 'week 12'
    population: str | None   # e.g. 'randomized', 'itt', 'per-protocol'
    n: int | str
    quote: str = ""          # verbatim context, for the audit trail


def compare_sample_sizes(reports: list[SampleSizeReport]) -> list[CheckResult]:
    """Compare every group of reports that share arm, time point and population."""
    results: list[CheckResult] = []
    groups: dict[tuple, list[tuple[SampleSizeReport, int]]] = defaultdict(list)
    for r in reports:
        key = (_norm(r.arm), _norm(r.timepoint), norm_population(r.population))
        if None in key:
            results.append(unassessable(CHECK, "arm, time point or population not stated; not matched",
                                        source=r.source, n=str(r.n)))
            continue
        try:
            groups[key].append((r, exact_int(r.n)))
        except (ValueError, TypeError) as e:
            results.append(unassessable(CHECK, f"invalid n: {e}", source=r.source))
    for key, items in groups.items():
        details = {"arm": key[0], "timepoint": key[1], "population": key[2],
                   "reports": [{"source": r.source, "n": n} for r, n in items]}
        if len(items) < 2:
            results.append(CheckResult(CHECK, Status.UNASSESSABLE, "only one report for this arm/time/population",
                                       details))
        elif len({n for _, n in items}) == 1:
            results.append(CheckResult(CHECK, Status.CONSISTENT, "all sources agree", details))
        else:
            results.append(CheckResult(CHECK, Status.INCONSISTENT,
                                       "sources disagree for the same arm, time point and population", details))
    return results


def check_arm_total(arm_ns, total, all_arms_listed: bool = False) -> CheckResult:
    """Per-arm sample sizes (same time point and population) must sum to the reported total."""
    if not all_arms_listed:
        return unassessable(CHECK, "not established that every arm is listed")
    try:
        ns = [exact_int(x) for x in arm_ns]
        t = exact_int(total)
    except (ValueError, TypeError) as e:
        return unassessable(CHECK, f"invalid input: {e}")
    details = {"arms": ns, "sum": sum(ns), "total": t}
    if sum(ns) == t:
        return CheckResult(CHECK, Status.CONSISTENT, "arms sum to total", details)
    if sum(ns) > t:
        return CheckResult(CHECK, Status.INCONSISTENT, f"arms sum to {sum(ns)}, more than the reported total {t}",
                           details)
    return CheckResult(CHECK, Status.UNRESOLVED, f"arms sum to {sum(ns)}, less than the reported total {t}", details)
