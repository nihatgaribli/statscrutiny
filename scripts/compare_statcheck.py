"""Validate src/statscrutiny/pvalues.py against the statcheck R package on synthetic results.

No article text is used. The script generates N reported results (seeded) in APA
style for t, F, chi-square, r and z, with reported p-values that are correct
(computed from the unrounded or the printed statistic), truncated, one-tailed,
slightly wrong, grossly wrong, or stated as inequalities. Each line is checked by
statcheck (default settings: two-tailed, alpha .05) and by our checker in three
configurations:

  A  strict  + two-tailed   like-for-like with statcheck defaults
  B  lenient + tails unstated (both accepted)   = the audit's flagging rule
  C  lenient + two-tailed   isolates the effect of accepting truncation

Expected: A agrees with statcheck except for documented convention differences;
B flags a subset of what statcheck flags (it is more permissive by design).

Outputs data/validation/statcheck/{cases.csv, statcheck_raw.csv, comparison.csv,
summary.json}. Needs R with the statcheck package; Rscript is found via $RSCRIPT,
PATH, or the standard Windows install folders.

Usage:  python scripts/compare_statcheck.py [--n 3000]
"""

from __future__ import annotations

import argparse
import csv
import glob
import json
import math
import os
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path

import numpy as np
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from statscrutiny.pvalues import check_pvalue_both  # noqa: E402

OUT = ROOT / "data" / "validation" / "statcheck"
R_SCRIPT = ROOT / "scripts" / "statcheck_compare.R"
CASE_SEED = 20261203
KINDS = {"p_from_unrounded": .30, "p_from_printed": .10, "truncated": .10, "one_tailed": .10,
         "small_error": .15, "gross": .10, "ineq_true": .10, "ineq_false": .05}
TESTS = {"t": .35, "F": .25, "chi2": .15, "r": .15, "z": .10}


def find_rscript() -> str:
    cands = [os.environ.get("RSCRIPT"), shutil.which("Rscript")]
    for base in (os.environ.get("LOCALAPPDATA", ""), os.environ.get("ProgramFiles", "")):
        cands += sorted(glob.glob(os.path.join(base, "Programs", "R", "R-*", "bin", "Rscript.exe")), reverse=True)
        cands += sorted(glob.glob(os.path.join(base, "R", "R-*", "bin", "Rscript.exe")), reverse=True)
    for c in cands:
        if c and Path(c).exists():
            return c
    sys.exit("Rscript not found: install R and the statcheck package, or set RSCRIPT.")


def num(x: float, d: int, lead_zero: bool = True) -> str:
    s = f"{x:.{d}f}"
    if not lead_zero:
        s = s.replace("0.", ".", 1) if s.startswith(("0.", "-0.")) else s
    return s


def p_two(test, x, df1, df2):
    """Two-tailed (t, z, r) or upper-tail (F, chi2) p of a statistic value."""
    if test == "t":
        return 2 * stats.t.sf(abs(x), df1)
    if test == "z":
        return 2 * stats.norm.sf(abs(x))
    if test == "r":
        return 2 * stats.t.sf(abs(x) * math.sqrt(df1 / (1 - x * x)), df1)
    if test == "F":
        return stats.f.sf(x, df1, df2)
    return stats.chi2.sf(x, df1)


def stat_for_p(test, p, df1, df2):
    if test == "t":
        return stats.t.isf(p / 2, df1)
    if test == "z":
        return stats.norm.isf(p / 2)
    if test == "r":
        t = stats.t.isf(p / 2, df1)
        return t / math.sqrt(t * t + df1)
    if test == "F":
        return stats.f.isf(p, df1, df2)
    return stats.chi2.isf(p, df1)


def make_case(rng: np.random.Generator, i: int) -> dict:
    test = rng.choice(list(TESTS), p=list(TESTS.values()))
    kind = rng.choice(list(KINDS), p=list(KINDS.values()))
    df1 = df2 = None
    if test == "t":
        df1 = int(rng.integers(5, 301))
    elif test == "F":
        df1, df2 = int(rng.choice([1, 2, 3, 4])), int(rng.integers(5, 301))
    elif test == "chi2":
        df1 = int(rng.integers(1, 7))
    elif test == "r":
        df1 = int(rng.integers(10, 301))
    u = rng.random()
    if u < .3:
        p_true = rng.uniform(.001, .999)
    elif u < .8:
        p_true = 10 ** rng.uniform(-5, math.log10(.2))
    else:
        p_true = rng.uniform(.03, .07)
    x = stat_for_p(test, p_true, df1, df2)
    if test in ("t", "z", "r") and rng.random() < .3:
        x = -x
    d_stat = 2 if test == "r" else int(rng.choice([2, 1, 3], p=[.8, .1, .1]))
    stat_s = num(x, d_stat, lead_zero=test != "r")
    if float(stat_s) == 0 or (test == "r" and abs(float(stat_s)) >= 1):
        return make_case(rng, i)
    p_print = float(p_two(test, float(stat_s), df1, df2))

    k = int(rng.choice([2, 3]))
    comp = "="

    def rounded(v):
        v = min(max(v, 0.0), .999)
        return num(v, k, lead_zero=False)

    def rounded_3(v):
        return num(min(max(v, 0.0), .999), 3, lead_zero=False)

    def truncated(v, digits):
        return num(math.floor(v * 10 ** digits) / 10 ** digits, digits, lead_zero=False)

    p_val, trunc = None, False          # value the printed p is meant to represent
    if kind == "p_from_unrounded":
        p_val = p_true
    elif kind == "p_from_printed":
        p_val = p_print
    elif kind == "truncated":
        p_val, trunc = p_print, True
    elif kind == "one_tailed" and test in ("t", "z", "r"):
        p_val = p_print / 2
    elif kind == "one_tailed":
        kind, p_val = "p_from_printed", p_print
    elif kind == "small_error":
        p_val = p_print * rng.uniform(.75, 1.33)
    elif kind == "gross":
        p_val = rng.uniform(.001, .999)
    elif kind == "ineq_true":
        b = next((b for b in (.001, .01, .05) if p_print < b), None)
        comp, p_s = ("<", num(b, 3 if b == .001 else 2, False)) if b else (">", ".05")
    else:  # ineq_false
        comp, p_s = (">", ".05") if p_print < .05 else ("<", ".05")
    if p_val is not None:
        p_s = truncated(p_val, k) if trunc else rounded(p_val)
        if float(p_s) == 0:
            # A p that prints as .00 is reported as "< .001" only if it really is below .001;
            # otherwise it is printed with three decimals (fixes mislabelled "correct" cases).
            if p_val < .001:
                comp, p_s = "<", ".001"
            else:
                p_s = truncated(p_val, 3) if trunc else rounded_3(p_val)

    label = {"t": f"t({df1})", "F": f"F({df1}, {df2})", "chi2": f"chi2({df1})", "r": f"r({df1})", "z": "z"}[test]
    return {"id": i + 1, "kind": kind, "test": test, "df1": df1, "df2": df2, "stat": stat_s, "comp": comp,
            "p": p_s, "text": f"Result: {label} = {stat_s}, p {comp} {p_s}"}


def ours(case: dict, tails) -> dict:
    df1 = None if case["df1"] is None else str(case["df1"])
    df2 = None if case["df2"] is None else str(case["df2"])
    return check_pvalue_both(case["test"], case["stat"], case["p"], case["comp"], df1, df2, tails=tails)


def flag(r) -> str:
    return {"inconsistent": "flag", "consistent": "ok", "unresolved": "ok"}.get(r.status.value, r.status.value)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=3000)
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)

    rng = np.random.Generator(np.random.PCG64(CASE_SEED))
    cases = [make_case(rng, i) for i in range(args.n)]
    with open(OUT / "cases.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(cases[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(cases)
    txt = OUT / "cases.txt"
    txt.write_text("\n".join(c["text"] for c in cases) + "\n", encoding="utf-8", newline="\n")

    raw = OUT / "statcheck_raw.csv"
    subprocess.run([find_rscript(), str(R_SCRIPT), str(txt), str(raw)], check=True)
    txt.unlink()
    with open(raw, encoding="utf-8") as f:
        sc_rows = list(csv.DictReader(f))
    sc = {}
    for r in sc_rows:
        sc.setdefault(int(r["source"]), r)
    versions = {"statcheck": sc_rows[0]["statcheck_version"], "R": sc_rows[0]["r_version"]}

    comp_rows = []
    for c in cases:
        s = sc.get(c["id"])
        a = ours(c, "two")["strict"]
        both_b = ours(c, None)
        b = both_b["lenient"]
        cc = ours(c, "two")["lenient"]
        comp_rows.append({
            "id": c["id"], "kind": c["kind"], "test": c["test"], "text": c["text"],
            "statcheck": "not_extracted" if s is None else ("flag" if s["error"] == "TRUE" else "ok"),
            "statcheck_decision_error": "" if s is None else s["decision_error"],
            "statcheck_computed_p": "" if s is None else s["computed_p"],
            "A_strict_two": flag(a), "A_crosses_alpha": a.details.get("crosses_alpha", ""),
            "B_lenient_unstated": flag(b), "B_crosses_alpha": b.details.get("crosses_alpha", ""),
            "C_lenient_two": flag(cc), "A_reason": a.reason, "B_reason": b.reason,
        })
    with open(OUT / "comparison.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(comp_rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(comp_rows)

    ext = [r for r in comp_rows if r["statcheck"] != "not_extracted"]
    summary = {"n_cases": len(cases), "case_seed": CASE_SEED, "versions": versions,
               "extracted_by_statcheck": len(ext), "kinds": dict(Counter(c["kind"] for c in cases)),
               "tests": dict(Counter(c["test"] for c in cases))}
    for cfg in ("A_strict_two", "B_lenient_unstated", "C_lenient_two"):
        tab = Counter((r["statcheck"], r[cfg]) for r in ext)
        summary[cfg] = {f"statcheck_{k[0]}__ours_{k[1]}": v for k, v in sorted(tab.items())}
        summary[cfg + "_agreement_pct"] = round(100 * sum(r["statcheck"] == r[cfg] for r in ext) / len(ext), 2)
    summary["B_flags_not_flagged_by_statcheck"] = sum(r["B_lenient_unstated"] == "flag" and r["statcheck"] == "ok"
                                                      for r in ext)
    dec = Counter((r["statcheck_decision_error"], str(r["A_crosses_alpha"])) for r in ext
                  if r["statcheck"] == "flag" and r["A_strict_two"] == "flag")
    summary["A_decision_error_vs_crosses_alpha"] = {f"{k[0]}__{k[1]}": v for k, v in sorted(dec.items())}
    # flags against the planted result type (the generator's intent), for every configuration
    by_kind = {}
    for r in ext:
        d = by_kind.setdefault(r["kind"], Counter())
        d["n"] += 1
        for cfg in ("statcheck", "A_strict_two", "C_lenient_two", "B_lenient_unstated"):
            d[cfg] += r[cfg] == "flag"
    summary["flags_by_kind"] = {k: dict(v) for k, v in sorted(by_kind.items())}
    per_test = {}
    for r in ext:
        d = per_test.setdefault(r["test"], Counter())
        d["n"] += 1
        d["A_agree"] += r["statcheck"] == r["A_strict_two"]
    summary["A_agreement_by_test"] = {k: dict(v) for k, v in sorted(per_test.items())}
    (OUT / "summary.json").write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
