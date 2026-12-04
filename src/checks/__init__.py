"""Deterministic numerical-consistency checks. Each check returns a CheckResult.

Families: p-values (pvalues), GRIM/GRIMMER (grim, grimmer), counts and
percentages (counts), sample sizes (samplesize). No language model is involved:
these functions decide whether an inconsistency exists.
"""

from .counts import check_count_sum, check_percentage, check_percentage_granularity, check_percentage_sum
from .grim import check_grim
from .grimmer import check_grimmer
from .pvalues import check_pvalue, check_pvalue_both
from .result import CheckResult, Status
from .samplesize import SampleSizeReport, check_arm_total, compare_sample_sizes

__all__ = [
    "CheckResult", "Status", "check_pvalue", "check_pvalue_both", "check_grim", "check_grimmer", "check_percentage",
    "check_percentage_granularity", "check_count_sum", "check_percentage_sum", "SampleSizeReport",
    "compare_sample_sizes", "check_arm_total",
]
