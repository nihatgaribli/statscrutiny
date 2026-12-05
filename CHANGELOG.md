# Changelog

All notable changes are listed here. Versions follow semantic versioning.

## [Unreleased]

### Changed
- A negative F or chi-square statistic is inconsistent (it cannot be negative), whatever p is reported.
- A negated sphericity correction ("no Greenhouse-Geisser correction", "the Huynh-Feldt correction was not
  applied", "without a sphericity correction") does not trigger the sphericity reading; negating other
  corrections in the same clause does not cancel it.
- Interval-valued df are no longer clamped at 1e-6, so very small fractional df keep their printed interval.

### Added
- Pilot reproducibility: `pilot_sample.py --from-manifest` fetches the archived article list without resampling
  and checks each text length; `pilot_check.py --baseline-src PATH` runs the historical 0.2.0 source (from tag
  `v0.2.0`) on the same texts, keeps the historical selection of results to verify, and decodes R's `<U+....>`
  escapes in statcheck output.

## [0.3.1] - 2026-12-05

### Fixed
- p-value ranges over interval-valued df (fractional or rounded df) and over the sphericity epsilon were taken
  from a coarse grid, which could miss an interior extremum and flag a compatible result (e.g. F(1.0, 4) =
  3.687921, p = .127215). The grid is now refined by bounded local optimisation, and a remaining gap of at most
  1e-7 gives `unresolved`, not `inconsistent`. Found in a pre-submission review.
- The sphericity cue now requires a correction (Greenhouse-Geisser, Huynh-Feldt, "corrected for sphericity");
  "sphericity was satisfied" no longer triggers it.

### Added
- Browser version (https://nihatgaribli.github.io/statscrutiny/): `web/index.html` runs statscrutiny with Pyodide;
  the text never leaves the browser. Deployed by `.github/workflows/pages.yml`.
- Pilot analysis: coverage of either tool, sampling frame, test-only and CI-only views, article-level counts,
  statcheck with `pZeroError = FALSE` (`scripts/statcheck_compare_nozero.R`), and a blinded second verification
  (`scripts/pilot_blind_sheet.py`; agreement with the first reported as Cohen's kappa).

### Changed
- Web page and guide: paste the full manuscript (corrections stated in the methods are read), what to check
  before using the same-Wald-test setting, and check tables by hand when no result is recognised.

## [0.3.0] - 2026-12-05

### Added
- Step-by-step guide for editors and reviewers without programming experience (`docs/GUIDE_FOR_EDITORS.md`).
- Readings suggested by the text (`check_text(..., context_readings=True)`, default): if the document mentions a
  sphericity correction (Greenhouse-Geisser, Huynh-Feldt), an F test with df1 >= 2 that fits with both df
  multiplied by some epsilon in [1/df1, 1] is unresolved; in sentences with "post hoc" or "pairwise", a reported
  p larger than the recomputed p is unresolved (it may be adjusted). `check_pvalue(..., sphericity=,
  possibly_adjusted=)`. Both were found as false alarms (of statcheck and statscrutiny 0.2.0) in a pilot.
- Pilot on real articles: `scripts/pilot_sample.py` (200 open-access 2024 articles from Europe PMC, seeded),
  `scripts/pilot_check.py` (statscrutiny 0.2.0 rules, current rules and statcheck on the same text),
  `scripts/pilot_sheet.py` (verification sheet), `scripts/pilot_analyze.py` (verified results and
  precision). Article text stays local (`data/pilot/private/`).

### Changed
- A reported "p < 0" (e.g. "p < 0.000") is now inconsistent (no p-value can be below 0); it was unassessable.
  Found in the pilot.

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
