# Changelog

All notable changes are listed here. Versions follow semantic versioning.

## [Unreleased]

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
