# Changelog

All notable changes are listed here. Versions follow semantic versioning.

## [Unreleased]

## [0.2.0] - 2026-12-05

### Added
- `extract_ci_results` and `ReportedCI`: named estimates with confidence intervals in medical reporting style
  (OR, RR, HR, IRR, risk/mean difference, beta; "95% CI a-b", "95% CI, a to b", "[a, b]"; optional P).
  `check_text` now checks them with `check_ci_pvalue`; CLI options `--ci-same-test` and `--ci-distribution`.
- `scripts/validate_ci.py`: synthetic validation of the CI path (1,000 estimates with planted errors).
- Validation summaries now report flags by planted error type and agreement by test type.

### Fixed
- Validation generator: a p-value that rounded to .00 was printed as "p < .001" even when it was above .001,
  so about 100 cases labelled correct were in fact inconsistent. It is now printed with three decimals.
  Agreement figures were recomputed (strict two-tailed: 2,998 / 3,000).
- Text extraction no longer includes a closing bracket that was opened before an estimate.

## [0.1.0] - 2026-12-05

First public release. The checks were first written for an audit of randomised trials and are released
here as a standalone package.

### Added
- p-value recomputation from t, F, chi-square, r and z (`check_pvalue`, `check_pvalue_both`) with
  lenient (rounding or truncation) and strict (round-to-nearest) modes.
- `df_method` for approximate df (Welch, Satterthwaite, Kenward-Roger) and for inference that the statistic
  and df do not determine (robust, permutation, bootstrap, mixed-model, GEE, cluster: unassessable).
- `details["p_form"]`: exact, inequality or ns.
- GRIM and GRIMMER (`check_grim`, `check_grimmer`), only for data declared integer-valued.
- Counts and percentages (`check_percentage`, `check_percentage_granularity`), sums of categories
  (`check_count_sum`, `check_percentage_sum`), sample sizes (`compare_sample_sizes`, `check_arm_total`).
  Sums flag only over-summing; under-summing is unresolved.
- Confidence interval, estimate and p-value consistency (`check_ci_pvalue`).
- Odds ratio, risk ratio and risk difference from 2 x 2 tables (`check_2x2`).
- APA-style text extraction (`extract_results`, `check_text`) and a command line interface
  (`statscrutiny text`, `statscrutiny csv`).
- Validation scripts against statcheck 1.6.1 (`scripts/compare_statcheck.py`,
  `scripts/validate_extraction.py`).
