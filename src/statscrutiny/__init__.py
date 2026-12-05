"""statscrutiny: conservative consistency checks for reported statistics.

Every check takes the numbers as printed (strings, so that trailing zeros keep
their meaning) and returns a CheckResult with one of four statuses:
CONSISTENT, INCONSISTENT, UNRESOLVED or UNASSESSABLE. Printed numbers are
treated as intervals (rounding or truncation), and a result is INCONSISTENT only
if it disagrees under every reasonable convention and supported interpretation.

Check families:
  p-values from t, F, chi2, r, z      check_pvalue, check_pvalue_both
  means and SDs of integer data       check_grim, check_grimmer
  counts and percentages              check_percentage, check_percentage_granularity,
                                      check_count_sum, check_percentage_sum
  sample sizes                        compare_sample_sizes, check_arm_total
  confidence intervals                check_ci_pvalue
  2 x 2 tables (OR, RR, RD)           check_2x2
  text (APA results; estimates + CIs)  extract_results, extract_ci_results, check_text
"""

from .ci import check_ci_pvalue
from .counts import check_count_sum, check_percentage, check_percentage_granularity, check_percentage_sum
from .extract import ReportedCI, ReportedResult, check_text, extract_ci_results, extract_results
from .grim import check_grim
from .grimmer import check_grimmer
from .pvalues import check_pvalue, check_pvalue_both
from .result import CheckResult, Status
from .samplesize import SampleSizeReport, check_arm_total, compare_sample_sizes
from .tables import check_2x2

__version__ = "0.3.0"

__all__ = [
    "CheckResult", "Status", "__version__",
    "check_pvalue", "check_pvalue_both",
    "check_grim", "check_grimmer",
    "check_percentage", "check_percentage_granularity", "check_count_sum", "check_percentage_sum",
    "SampleSizeReport", "compare_sample_sizes", "check_arm_total",
    "check_ci_pvalue", "check_2x2",
    "ReportedResult", "ReportedCI", "extract_results", "extract_ci_results", "check_text",
]
