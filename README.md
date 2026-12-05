# statscrutiny

[![PyPI](https://img.shields.io/pypi/v/statscrutiny)](https://pypi.org/project/statscrutiny/)
[![tests](https://github.com/nihatgaribli/statscrutiny/actions/workflows/tests.yml/badge.svg)](https://github.com/nihatgaribli/statscrutiny/actions/workflows/tests.yml)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24860282.svg)](https://doi.org/10.5281/zenodo.24860282)

Conservative consistency checks for reported statistics, in Python.

statscrutiny recomputes what can be recomputed from the numbers an article prints
and reports where they cannot all be true at once. It covers p-values from t, F,
χ², r and z statistics (like statcheck), GRIM and GRIMMER for means and SDs of
integer data, counts and percentages, sums of categories, sample sizes across
the parts of a report, confidence intervals against estimates and p-values, and
odds ratios, risk ratios and risk differences against their 2 × 2 tables.

Two design rules make it suitable for screening by editors, reviewers and
meta-researchers, where a false alarm costs an author's time and reputation:

1. **Printed numbers are intervals.** `2.35` stands for every true value that
   rounding (any tie rule) or truncation would print as `2.35`. Arithmetic on
   printed values is exact (fractions).
2. **A result is flagged only if it is inconsistent under every reasonable
   reading.** Readings the article does not rule out (one- or two-tailed,
   rounded Welch df, another denominator, a different CI method, a swapped
   reference group) give `unresolved`, not an error. Checks that do not apply
   give `unassessable` and are counted as missing coverage, never as passed.

## Installation

```bash
pip install statscrutiny
pip install git+https://github.com/nihatgaribli/statscrutiny   # development version
```

Python 3.11 or newer; depends on NumPy and SciPy.

## Quick start

**No installation:** paste text into the [browser version](https://nihatgaribli.github.io/statscrutiny/); it runs entirely in your browser, so the
text is not sent anywhere.

New to Python? See the [step-by-step guide for editors and reviewers](docs/GUIDE_FOR_EDITORS.md).

### Check results in text

statscrutiny reads plain text. Convert a manuscript first, e.g. `pandoc manuscript.docx -t plain -o manuscript.txt`
or `pdftotext article.pdf` (tables are not read; enter them as CSV).

```bash
statscrutiny text manuscript.txt
```

```text
   t(58) = 2.31, p = .024                 consistent    recomputed p compatible with reported p
!! F(2, 116) = 3.41, p = .40              inconsistent  recomputed p incompatible with reported p under every rounding/truncation convention and changes significance at alpha
   t(40) = 2.80, p = .03                  unassessable  adjusted or corrected p-value cannot be recomputed from the statistic
   OR 1.85, 95% CI 1.12-3.05, P = .016    consistent    order: estimate can lie inside its confidence interval; direction: CI and p agree on significance
   HR 0.72; 95% CI 0.55 to 0.94; P = .09  unresolved    direction: CI excludes the null but p >= 0.05 is reported (CI and p may come from different methods)
!! mean difference 4.10, 95% CI 4.50 to 7.20  inconsistent  order: estimate lies outside its confidence interval
```

Two kinds of results are recognised: APA-style test results (`t(28) = 2.20, p = .036`) and named estimates with
confidence intervals as written in medical journals (`OR 1.85, 95% CI 1.12-3.05, P = .016`,
`HR, 0.72; 95% CI, 0.55 to 0.94; P = .09`).

Options: `--format csv|json`, `--mode strict` (round-to-nearest only, closest to
statcheck), `--tails two`, `--only-flags`, `--fail-on-flag`, `--ci-same-test` (each CI and its p come from the
same Wald test, so a disagreement is a flag), `--ci-distribution z` (also recompute p from the CI). `statscrutiny csv results.csv`
checks one result per row (columns `test, stat, p, comparator, df1, df2, n, tails,
adjusted, df_method`).

### From Python

Pass printed numbers as strings, so that trailing zeros keep their meaning.

```python
import statscrutiny as sc

sc.check_pvalue("t", "2.20", ".036", df1="28").status            # consistent
sc.check_pvalue("F", "3.41", ".40", df1="2", df2="57").details["crosses_alpha"]   # True
sc.check_pvalue("t", "3.10", ".07", df1="2", tails="two").status  # unresolved: fits only a rounded Welch df

sc.check_grim("5.19", 28, integer_data=True).status               # inconsistent: no integer total gives 5.19
sc.check_grimmer("3.48", "1.12", 25, integer_data=True).status
sc.check_percentage(23, 64, "39.1").status                        # inconsistent (23/64 = 35.9%)
sc.check_count_sum([20, 15, 6], 40, mutually_exclusive=True).status   # inconsistent: over-summing

sc.check_ci_pvalue("2.50", "0.50", "4.50", ".14").status          # unresolved: CI excludes 0 but p = .14
sc.check_ci_pvalue("2.50", "0.50", "4.50", ".14", same_test=True).status   # inconsistent
sc.check_2x2(20, 30, 10, 40, "OR", "2.67", "1.09", "6.52").status # consistent (Woolf CI)

for found, result in sc.check_text("Participants improved, t(28) = 2.20, p = .036."):
    print(found.text, result.status)
```

Every check returns a `CheckResult(check, status, reason, details)`.

| Status | Meaning |
| --- | --- |
| `consistent` | the numbers can agree under some rounding convention and supported interpretation |
| `inconsistent` | they disagree under every convention and every supported interpretation (a flag) |
| `unresolved` | they disagree as stated but agree under another plausible reading the article does not rule out |
| `unassessable` | the check does not apply (adjusted statistics, missing inputs, undeclared integer data, ...) |

## Checks

| Function | Method | Rules |
| --- | --- | --- |
| `check_pvalue`, `check_pvalue_both` | recompute p from t, F, χ², r, z and df (statcheck; Nuijten et al., 2016) | lenient (rounding or truncation; used for flags) and strict (round-to-nearest) modes; either tail only for t, z, r when unstated, F and χ² upper-tailed; `p < x`, `p > x`, `ns` checked as sets; integer df that fit only as a rounded Welch df → unresolved; `df_method='welch'/'satterthwaite'/'kenward-roger'` treats df as approximate; robust, permutation, bootstrap, mixed-model, GEE and cluster inference → unassessable; adjusted p → unassessable; `crosses_alpha` marks errors that change significance |
| `check_grim` | GRIM (Brown & Heathers, 2017) | only when the caller declares integer (or 1/k item-mean) data; unadjusted means; unassessable when n·k ≥ 10^decimals |
| `check_grimmer` | GRIMMER (Anaya, 2016) | sum of squares an integer of the same parity as the sum; SD with n − 1 or n accepted when unstated |
| `check_percentage`, `check_percentage_granularity` | count/denominator vs percentage | an alternative reported denominator that fits → unresolved |
| `check_count_sum`, `check_percentage_sum` | sums of categories | only for mutually exclusive categories; over-summing → inconsistent, under-summing → unresolved |
| `compare_sample_sizes`, `check_arm_total` | sample sizes across abstract, flow diagram, tables | compared only for the same arm, time point and population; attrition is never an error |
| `check_ci_pvalue` | CI ↔ estimate ↔ p (Altman & Bland, 2011) | estimate outside its CI → inconsistent; CI excludes the null but p ≥ α (or the reverse) → inconsistent only if the CI and p are declared to come from the same Wald test, else unresolved; with a declared z or t distribution, p is recomputed from the CI; ratio measures on the log scale |
| `check_2x2` | OR, RR, RD from a 2 × 2 table | exact point estimate; Haldane correction accepted for zero cells; match only with the reference swapped → unresolved; CI vs Woolf (OR), Katz (RR), Wald (RD) → unresolved unless the method is declared |
| `extract_results`, `extract_ci_results`, `check_text` | results in plain text | t, F, r, χ² (incl. `N =`), z; comma or semicolon before p; any minus sign; tails and p-value adjustment read from the same sentence; OR, RR, HR, IRR, risk/mean difference, β with a CI and optional p |

All are necessary-condition tests: passing them does not show that a number is correct.

## Comparison with statcheck

| | statcheck (R) | statscrutiny (Python) |
| --- | --- | --- |
| p from t, F, χ², r, z | yes | yes |
| printed numbers | rounding of the statistic | rounding **or truncation** of every number, exact arithmetic |
| one-tailed tests | two-tailed by default; one-tailed through options | either tail accepted when unstated (t, z, r); stated tails read from the sentence |
| outcome | error / decision error | consistent / inconsistent / unresolved / unassessable, `crosses_alpha` |
| text extraction | PDF, HTML, text | plain text |
| GRIM, GRIMMER, percentages, sums, sample sizes, CI, 2 × 2 tables | no | yes |

Validation (scripts in `scripts/`, data in `data/validation/`), statcheck 1.6.1 on R 4.6.2:

* **p-values against planted errors**: 3,000 synthetic APA results (seed 20261203). Flags by planted type:

  | Planted type | n | statcheck | strict, two-tailed | lenient, two-tailed | default |
  | --- | --- | --- | --- | --- | --- |
  | correct or true inequality | 1,583 | 0 | 0 | 0 | 0 |
  | truncated p | 295 | 51 | 50 | 0 | 0 |
  | halved p, tails unstated | 183 | 134 | 134 | 119 | 0 |
  | small error (p × 0.75–1.33) | 457 | 242 | 241 | 211 | 208 |
  | false inequality | 168 | 164 | 164 | 161 | 142 |
  | gross error | 314 | 313 | 313 | 313 | 310 |

  Strict two-tailed mode agrees with statcheck on 2,998 / 3,000; both differences fit a rounded Welch df and are
  `unresolved`. The default rule never flags a result that statcheck accepts.
* **text extraction**: the same 3,000 results written in varied formats (seed 20261205). statscrutiny extracted
  3,000 with every value correct, statcheck 2,354 (it does not read a semicolon before p, the superscript ²,
  or a z at the start of a line). On the 2,354 extracted by both, strict two-tailed flags agreed on 2,352
  (99.92%).
* **estimates with confidence intervals** (`scripts/validate_ci.py`): 1,000 synthetic estimates in medical
  reporting formats (seed 20261206), all extracted correctly. No correct result flagged; all 78 estimates outside
  their CI flagged; with a declared Wald test, 135/135 p-values on the wrong side of .05 and 117/119 random
  p-values flagged (without the declaration these are `unresolved`).

* **pilot on real articles** (`scripts/pilot_*.py`): 200 open-access 2024 articles from Europe PMC (100 Frontiers
  in Psychology, 100 randomized trials; seed 20261207). At least one result was read by either tool in 44
  articles. Every flagged result and 50 random consistent results were verified by hand against the full article. To use the fixed article list,
  run `python scripts/pilot_sample.py --from-manifest`. For the historical comparison, extract the `src`
  directory from tag `v0.2.0` and pass its path to `python scripts/pilot_check.py --baseline-src PATH`.
  Reproducing the human adjudications requires the private verdict sheets. The archived pilot totals are:

  | Tool and rules | Flags | Verified errors | Not errors | Cannot tell |
  | --- | --- | --- | --- | --- |
  | statscrutiny 0.2.0 (pre-specified) | 20 | 13 | 6 | 1 |
  | statscrutiny with sphericity / post hoc readings and "p < 0" rule (exploratory) | 15 | 14 | 0 | 1 |
  | statcheck 1.6.1 | 35 | 12 | 22 | 1 |
  | statcheck 1.6.1, `pZeroError = FALSE` | 23 | 12 | 10 | 1 |
  | random consistent results (statscrutiny; 50 of 266) | 50 | 0 | 47 | 3 |

  44 articles had results readable by either tool (43 statscrutiny, 24 statcheck). Counts are result occurrences;
  12 of statcheck's 22 false alarms are "p = 0.000", which it counts as an error by default. The readings were added
  after the pilot, from its false alarms, so their row is exploratory. Verdicts are from a second verification with
  tool outputs hidden (86/87 agreement with the first). Article-level results
  are kept private (`data/pilot/private/`, not in this repository): flags should not be published before authors
  are contacted. Aggregates: `data/pilot/summary.json`, `data/pilot/verification_summary.json`.

The synthetic data and the format mix were chosen by the developer; they show behaviour on known error types.

## Citing

Garibli N. statscrutiny: conservative consistency checks for reported statistics [software]. Zenodo; 2026.
https://doi.org/10.5281/zenodo.24860282 (all versions; version 0.3.1: https://doi.org/10.5281/zenodo.24865378).
See also `CITATION.cff`.

## Contributing

Bug reports and pull requests are welcome; see `CONTRIBUTING.md`.

## Licence

MIT. See `LICENSE`.

## References

* Altman DG, Bland JM. How to obtain the P value from a confidence interval. BMJ. 2011;343:d2304.
* Anaya J. The GRIMMER test: a method for testing the validity of reported measures of variability. PeerJ Preprints. 2016;4:e2400v1.
* Brown NJL, Heathers JAJ. The GRIM test: a simple technique detects numerous anomalies in the reporting of results in psychology. Soc Psychol Personal Sci. 2017;8(4):363-9.
* Nuijten MB, Hartgerink CHJ, van Assen MALM, Epskamp S, Wicherts JM. The prevalence of statistical reporting errors in psychology (1985-2013). Behav Res Methods. 2016;48(4):1205-26.
