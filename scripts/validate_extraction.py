"""Validate statscrutiny's APA text extraction against statcheck on varied formatting.

The 3,000 synthetic results of compare_statcheck.py (same seed, so the same
statistics and p-values) are written in randomly varied APA-style formats: spacing,
minus sign (hyphen or unicode minus), chi-square symbol, sample size in the chi-square
parentheses, separator before p, leading zero of p, upper-case Z, and a short
sentence around the result. Both tools read the same lines:

  * extraction: did each tool find the result, and do the extracted test type, df,
    statistic, comparator and p equal the values that were printed?
  * end to end: for results both tools extracted, does statscrutiny's strict
    two-tailed check (check_text(..., mode='strict', tails='two')) agree with
    statcheck's error flag?

Usage: python scripts/validate_extraction.py   (needs R and the statcheck package)
Writes data/validation/extraction/{cases.csv, statcheck_raw.csv, comparison.csv, summary.json}.
"""

from __future__ import annotations

import csv
import importlib.util
import json
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from statscrutiny import check_text, extract_results  # noqa: E402

spec = importlib.util.spec_from_file_location("compare_statcheck", ROOT / "scripts" / "compare_statcheck.py")
cs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cs)

OUT = ROOT / "data" / "validation" / "extraction"
STYLE_SEED = 20261205
SENTENCES = ["Result: {}", "The difference was {}.", "As expected, {}, which supports the hypothesis.",
             "We observed an effect ({}).", "{}."]


def render(case: dict, rng: np.random.Generator) -> tuple[str, dict]:
    """Format one case in a random APA-style variant; return the text and the style choices."""
    st = {
        "space": bool(rng.random() < .8),
        "paren_space": bool(rng.random() < .15),
        "minus": str(rng.choice(["-", "−"], p=[.7, .3])),
        "sep": str(rng.choice([", ", "; "], p=[.85, .15])),
        "lead0": bool(rng.random() < .2),
        "chi": str(rng.choice(["χ2", "χ²", "chi2"], p=[.5, .3, .2])),
        "chiN": bool(rng.random() < .4),
        "Z": bool(rng.random() < .3),
        "sentence": int(rng.integers(len(SENTENCES))),
    }
    eq = " = " if st["space"] else "="
    ps = " " if st["paren_space"] else ""
    stat = case["stat"].replace("-", st["minus"])
    p = case["p"]
    if st["lead0"] and p.startswith("."):
        p = "0" + p
    comp = case["comp"]
    pc = f" {comp} " if st["space"] else comp
    t = case["test"]
    if t == "t":
        head = f"t{ps}({case['df1']})"
    elif t == "F":
        head = f"F{ps}({case['df1']},{' ' if st['space'] else ''}{case['df2']})"
    elif t == "r":
        head = f"r{ps}({case['df1']})"
    elif t == "chi2":
        n = int(rng.integers(30, 3000))
        nn = f", N = {n:,}" if st["chiN"] else ""
        head = f"{st['chi']}{ps}({case['df1']}{nn})"
    else:
        head = "Z" if st["Z"] else "z"
    result = f"{head}{eq}{stat}{st['sep']}p{pc}{p}"
    return SENTENCES[st["sentence"]].format(result), st


def same_num(a: str | None, b) -> bool:
    try:
        return abs(float(str(a).replace("−", "-")) - float(b)) < 1e-9
    except (TypeError, ValueError):
        return False


def statcheck_df(s: dict, c: dict) -> bool:
    """statcheck stores the single df of t and r in `df2`, of chi2 in `df1`; F uses both; z none."""
    na = lambda v: v in ("", "NA", None)  # noqa: E731
    if c["test"] in ("t", "r"):
        return same_num(s["df2"], c["df1"]) and na(s["df1"])
    if c["test"] == "chi2":
        return same_num(s["df1"], c["df1"]) and na(s["df2"])
    if c["test"] == "F":
        return same_num(s["df1"], c["df1"]) and same_num(s["df2"], c["df2"])
    return na(s["df1"]) and na(s["df2"])


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    rng = np.random.Generator(np.random.PCG64(cs.CASE_SEED))
    cases = [cs.make_case(rng, i) for i in range(3000)]
    srng = np.random.Generator(np.random.PCG64(STYLE_SEED))
    for c in cases:
        c["text"], c["style"] = render(c, srng)

    with open(OUT / "cases.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["id", "kind", "test", "df1", "df2", "stat", "comp", "p", "text", "style"])
        for c in cases:
            w.writerow([c["id"], c["kind"], c["test"], c["df1"], c["df2"], c["stat"], c["comp"], c["p"], c["text"],
                        json.dumps(c["style"], ensure_ascii=False)])

    txt = OUT / "cases.txt"
    txt.write_text("\n".join(c["text"] for c in cases) + "\n", encoding="utf-8", newline="\n")
    raw = OUT / "statcheck_raw.csv"
    subprocess.run([cs.find_rscript(), str(cs.R_SCRIPT), str(txt), str(raw)], check=True)
    txt.unlink()
    with open(raw, encoding="utf-8") as f:
        sc_rows = list(csv.DictReader(f))
    sc = {}
    for r in sc_rows:
        sc.setdefault(int(r["source"]), r)

    rows = []
    for c in cases:
        ours = extract_results(c["text"])
        o = ours[0] if len(ours) == 1 else None
        s = sc.get(c["id"])
        o_fields = o is not None and (
            o.test == c["test"] and str(o.df1 or "") == str(c["df1"] or "") and str(o.df2 or "") == str(c["df2"] or "")
            and same_num(o.stat, c["stat"]) and o.comparator == c["comp"] and same_num(o.p, c["p"]))
        s_type = {"t": "t", "F": "F", "r": "r", "Chi2": "chi2", "Z": "z"}.get(s["test_type"]) if s else None
        s_fields = s is not None and s_type == c["test"] and statcheck_df(s, c) and (
            same_num(s["test_value"], c["stat"]) and s["p_comp"] == c["comp"] and same_num(s["reported_p"], c["p"]))
        ours_flag = ""
        if o is not None:
            res = check_text(c["text"], mode="strict", tails="two")[0][1]
            ours_flag = {"inconsistent": "flag", "consistent": "ok", "unresolved": "ok"}.get(res.status.value,
                                                                                         res.status.value)
        rows.append({"id": c["id"], "test": c["test"], "text": c["text"],
                     "ours_extracted": len(ours), "ours_fields_correct": bool(o_fields),
                     "statcheck_extracted": s is not None, "statcheck_fields_correct": bool(s_fields),
                     "ours_flag": ours_flag,
                     "statcheck_flag": "" if s is None else ("flag" if s["error"] == "TRUE" else "ok"),
                     "minus": "unicode" if c["style"]["minus"] != "-" else "hyphen",
                     "separator": "semicolon" if c["style"]["sep"].startswith(";") else "comma",
                     "chi_symbol": c["style"]["chi"] if c["test"] == "chi2" else ""})
    with open(OUT / "comparison.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)

    n = len(rows)
    both = [r for r in rows if r["ours_extracted"] == 1 and r["statcheck_extracted"]]
    by = defaultdict(lambda: Counter())
    for r in rows:
        for key in (f"test={r['test']}", f"minus={r['minus']}", f"separator={r['separator']}") + ((f"chi={r['chi_symbol']}",) if r["chi_symbol"]
                                                                   else ()):
            by[key]["n"] += 1
            by[key]["ours"] += r["ours_extracted"] == 1
            by[key]["statcheck"] += r["statcheck_extracted"]
    summary = {
        "n_cases": n, "case_seed": cs.CASE_SEED, "style_seed": STYLE_SEED,
        "versions": {"statcheck": sc_rows[0]["statcheck_version"] if sc_rows else None,
                     "R": sc_rows[0]["r_version"] if sc_rows else None},
        "ours_extracted": sum(r["ours_extracted"] == 1 for r in rows),
        "ours_extracted_more_than_one": sum(r["ours_extracted"] > 1 for r in rows),
        "ours_fields_correct": sum(r["ours_fields_correct"] for r in rows),
        "statcheck_extracted": sum(r["statcheck_extracted"] for r in rows),
        "statcheck_fields_correct": sum(r["statcheck_fields_correct"] for r in rows),
        "extracted_by_both": len(both),
        "end_to_end_strict_two": {f"statcheck_{a}__ours_{b}": v for (a, b), v in
                                  sorted(Counter((r["statcheck_flag"], r["ours_flag"]) for r in both).items())},
        "end_to_end_agreement_pct": round(100 * sum(r["statcheck_flag"] == r["ours_flag"] for r in both)
                                          / max(len(both), 1), 2),
        "extraction_by_subgroup": {k: dict(v) for k, v in sorted(by.items())},
    }
    (OUT / "summary.json").write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
