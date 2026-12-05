"""Synthetic validation of confidence-interval extraction and checking (medical reporting style).

1,000 estimates with large-sample (Wald) 95% confidence intervals and two-sided p-values are generated
(seed 20261206): ratio measures (OR, RR, HR; log scale) and differences (mean difference, risk difference,
beta). Each result is printed in one of five reporting formats and is either correct or carries one planted
error:

  correct        estimate, CI and p printed from the same Wald test (rounded to 2 decimals; p to 2-3)
  p_small        p multiplied by a factor in [0.5, 0.8] or [1.25, 2.0]
  p_gross        p replaced by a random value in (0.001, 0.999)
  direction      p reported on the other side of 0.05 from the CI (CI excludes the null but p >= .05,
                 or the reverse)
  est_outside    estimate printed outside its own CI

statscrutiny reads each line with extract_ci_results and checks it with check_ci_pvalue under two
declarations: undeclared (default: a CI/p disagreement is unresolved) and same Wald test with the normal
distribution (same_test=True, distribution='z'). Output: data/validation/ci/{cases.csv, summary.json}.

Usage: python scripts/validate_ci.py
"""

from __future__ import annotations

import csv
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from statscrutiny import check_ci_pvalue, extract_ci_results  # noqa: E402

OUT = ROOT / "data" / "validation" / "ci"
SEED = 20261206
N = 1000
KINDS = {"correct": .60, "p_small": .10, "p_gross": .10, "direction": .12, "est_outside": .08}
RATIO = ["OR", "RR", "HR", "odds ratio", "hazard ratio"]
DIFF = ["MD", "mean difference", "RD", "difference", "beta"]
FORMATS = [
    "{m} {e} (95% CI {lo}–{hi}), P = {p}",
    "{m}, {e}; 95% CI, {lo} to {hi}; P = {p}",
    "the {m} was {e} (95% CI {lo}-{hi}; P = {p})",
    "{m} = {e}, 95% CI [{lo}, {hi}], p = {p}",
    "{m} {e} (95% confidence interval {lo} to {hi}, P = {p})",
]
Z = stats.norm.ppf(.975)


def fmt_p(p: float, rng) -> str:
    if p < .001:
        return "<.001"
    d = 3 if (p < .01 or rng.random() < .5) else 2
    s = f"{p:.{d}f}"
    if float(s) == 0:
        s = f"{p:.3f}"
    return s


def make_case(rng, i: int) -> dict:
    kind = str(rng.choice(list(KINDS), p=list(KINDS.values())))
    ratio = rng.random() < .6
    if ratio:
        b, se = rng.normal(0, .6), rng.uniform(.05, .5)
        est, lo, hi = math.exp(b), math.exp(b - Z * se), math.exp(b + Z * se)
        measure = str(rng.choice(RATIO))
    else:
        b, se = rng.normal(0, 3), rng.uniform(.2, 2)
        est, lo, hi = b, b - Z * se, b + Z * se
        measure = str(rng.choice(DIFF))
    p = 2 * stats.norm.sf(abs(b) / se)
    e_s, lo_s, hi_s = f"{est:.2f}", f"{lo:.2f}", f"{hi:.2f}"
    if ratio and float(lo_s) <= 0:
        return make_case(rng, i)
    excludes = (float(lo_s) > (1 if ratio else 0)) or (float(hi_s) < (1 if ratio else 0))
    if kind == "p_small":
        f = rng.uniform(.5, .8) if rng.random() < .5 else rng.uniform(1.25, 2.0)
        p = min(p * f, .999)
    elif kind == "p_gross":
        p = rng.uniform(.001, .999)
    elif kind == "direction":
        p = rng.uniform(.06, .9) if excludes else rng.uniform(.001, .04)
    elif kind == "est_outside":
        width = float(hi_s) - float(lo_s)
        e_s = f"{float(hi_s) + max(.05, .3 * width):.2f}" if rng.random() < .5 else \
            f"{float(lo_s) - max(.05, .3 * width):.2f}"
        if ratio and float(e_s) <= 0:
            e_s = f"{float(hi_s) + max(.05, .3 * width):.2f}"
    p_s = fmt_p(p, rng)
    comp, p_num = ("<", ".001") if p_s.startswith("<") else ("=", p_s)
    template = FORMATS[int(rng.integers(len(FORMATS)))]
    text = template.format(m=measure, e=e_s, lo=lo_s, hi=hi_s, p=p_s).replace("P = <.001", "P < .001") \
        .replace("p = <.001", "p < .001")
    text = text[0].upper() + text[1:]
    return {"id": i + 1, "kind": kind, "scale": "ratio" if ratio else "difference", "measure": measure,
            "estimate": e_s, "lower": lo_s, "upper": hi_s, "comparator": comp, "p": p_num,
            "text": f"In the main analysis, {text}."}


def flag(status: str) -> str:
    return {"inconsistent": "flag", "unresolved": "unresolved"}.get(status, "ok")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    rng = np.random.Generator(np.random.PCG64(SEED))
    cases = [make_case(rng, i) for i in range(N)]
    rows, by_kind = [], defaultdict(Counter)
    extracted = correct_fields = 0
    for c in cases:
        found = extract_ci_results(c["text"])
        row = dict(c)
        ok = len(found) == 1
        extracted += ok
        if ok:
            f = found[0]
            fields = (f.scale == c["scale"] and f.estimate == c["estimate"] and f.lower == c["lower"]
                      and f.upper == c["upper"] and f.comparator == c["comparator"] and f.p == c["p"])
            correct_fields += fields
            undeclared = check_ci_pvalue(f.estimate, f.lower, f.upper, f.p, f.comparator, level=f.level,
                                         scale=f.scale)
            declared = check_ci_pvalue(f.estimate, f.lower, f.upper, f.p, f.comparator, level=f.level,
                                       scale=f.scale, same_test=True, distribution="z")
            row.update(undeclared=flag(undeclared.status.value), declared=flag(declared.status.value),
                       declared_reason=declared.reason)
        else:
            row.update(undeclared="not_extracted", declared="not_extracted", declared_reason="")
        rows.append(row)
        k = by_kind[c["kind"]]
        k["n"] += 1
        for cfg in ("undeclared", "declared"):
            k[f"{cfg}_{row[cfg]}"] += 1
    with open(OUT / "cases.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    summary = {"n_cases": N, "seed": SEED, "kinds": dict(Counter(c["kind"] for c in cases)),
               "extracted": extracted, "fields_correct": correct_fields,
               "by_kind": {k: dict(v) for k, v in sorted(by_kind.items())}}
    (OUT / "summary.json").write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
