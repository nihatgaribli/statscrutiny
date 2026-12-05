"""Pilot, step 4: summarise the hand verification of data/pilot/private/verification.xlsx.

Each selected result was verified twice by the author against the full article (extraction correct: yes/no;
verdict: error / not an error / cannot tell): first on the sheet that showed the tools' statuses
(verification.xlsx), then on a sheet with tool outputs and earlier verdicts hidden (blind_adjudication.xlsx,
mapped back through blind_key.csv). The second, blinded verdicts are the reference; agreement between the two
is reported (Cohen's kappa). This script computes, for statscrutiny 0.2.0 (pre-specified
rules), statscrutiny with the context readings, and statcheck 1.6.1:
  * flags and how many were verified errors (precision, among decided verdicts and overall);
  * verified errors in the random sample of 50 consistent results (missed errors), with Wilson 95% CIs.

Outputs
  data/pilot/private/verified.csv      one row per verified result (local only)
  data/pilot/verification_summary.json (public)

Usage: python scripts/pilot_analyze.py
"""

from __future__ import annotations

import csv
import json
import math
import sys
from collections import Counter
from pathlib import Path

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from statscrutiny import __version__, check_text  # noqa: E402
PILOT = ROOT / "data" / "pilot"
FIELDS = ["id", "selected_because", "stratum", "pmcid", "kind", "result", "statscrutiny_prespecified",
          "statscrutiny", "statscrutiny_current", "statcheck", "extraction_correct", "verdict_first", "verdict"]


def cohen_kappa(pairs: list[tuple[str, str]]) -> float:
    n = len(pairs)
    cats = sorted({c for pair in pairs for c in pair})
    po = sum(a == b for a, b in pairs) / n
    pe = sum((sum(a == c for a, _ in pairs) / n) * (sum(b == c for _, b in pairs) / n) for c in cats)
    return round((po - pe) / (1 - pe), 4) if pe < 1 else 1.0


def wilson(k: int, n: int, z: float = 1.959964) -> list[float]:
    if n == 0:
        return [math.nan, math.nan]
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(max(0.0, c - h), 4), round(min(1.0, c + h), 4)]


def precision(rows: list[dict], flagged) -> dict:
    fl = [r for r in rows if flagged(r)]
    v = Counter(r["verdict"] for r in fl)
    decided = v["error"] + v["not an error"]
    return {"flags": len(fl), "articles": len({r["pmcid"] for r in fl}), "verdicts": dict(v),
            "precision_decided": round(v["error"] / decided, 4) if decided else None,
            "precision_decided_ci95": wilson(v["error"], decided),
            "precision_all": round(v["error"] / len(fl), 4) if fl else None}


def article_view(rows: list[dict], flagged) -> dict:
    """Article-level view: flagged articles, those with a verified error, those whose flags were all non-errors."""
    arts: dict[str, Counter] = {}
    for r in rows:
        if flagged(r):
            arts.setdefault(r["pmcid"], Counter())[r["verdict"]] += 1
    return {"flagged_articles": len(arts),
            "with_verified_error": sum(1 for c in arts.values() if c["error"]),
            "only_false_alarms": sum(1 for c in arts.values() if not c["error"] and not c["cannot tell"]),
            "unique_flags": len({(r["pmcid"], r["result"]) for r in rows if flagged(r)})}


def extra_metrics(rows: list[dict]) -> dict:
    """Coverage, sampling frame, matched views and the statcheck pZeroError = FALSE sensitivity analysis."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("pilot_check", ROOT / "scripts" / "pilot_check.py")
    pc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pc)
    with open(PILOT / "sample.csv", encoding="utf-8") as f:
        sample = list(csv.DictReader(f))
    with open(PILOT / "private" / "results.csv", encoding="utf-8") as f:
        results = list(csv.DictReader(f))

    def sc_rows(name):
        with open(PILOT / "private" / name, encoding="utf-8") as f:
            return [r | {"pmcid": sample[int(r["source"]) - 1]["pmcid"]} for r in csv.DictReader(f)]

    sc_default, sc_nozero = sc_rows("statcheck_raw.csv"), sc_rows("statcheck_raw_nozero.csv")
    ours = {r["pmcid"] for r in results if r["statscrutiny"] != "not_extracted"}
    theirs = {r["pmcid"] for r in sc_default}
    selected = {(r["pmcid"], r["result"]) for r in rows if r["selected_because"] != "random consistent"}
    eligible = [r for r in results if r["statscrutiny"] == "consistent" and (r["pmcid"], r["result"]) not in selected]
    nozero_flags = {(r["pmcid"], pc.key(r["raw"])) for r in sc_nozero if r["error"] == "TRUE"}
    pre = lambda r: r["statscrutiny_prespecified"] == "inconsistent"  # noqa: E731
    return {
        "coverage_articles": {"statscrutiny": len(ours), "statcheck": len(theirs), "both": len(ours & theirs),
                              "either": len(ours | theirs)},
        "random_sample_frame": {"eligible_consistent_results": len(eligible),
                                "all_consistent_results": sum(r["statscrutiny"] == "consistent" for r in results)},
        "statscrutiny_0.2.0_test_results_only": precision(rows, lambda r: pre(r) and r["kind"] == "test"),
        "statscrutiny_0.2.0_ci_results_only": precision(rows, lambda r: pre(r) and r["kind"] == "ci"),
        "statscrutiny_0.2.0_test_flags_also_flagged_by_statcheck": sum(
            1 for r in rows if pre(r) and r["kind"] == "test" and r["statcheck"] == "error"),
        "article_level": {"statscrutiny_0.2.0": article_view(rows, pre),
                          "statscrutiny_current": article_view(rows, lambda r: r["statscrutiny_current"] == "inconsistent"),
                          "statcheck": article_view(rows, lambda r: r["statcheck"] == "error")},
        "statcheck_pZeroError_FALSE": precision(
            rows, lambda r: r["statcheck"] == "error" and (r["pmcid"], pc.key(r["result"])) in nozero_flags),
        "note": "Counts are result occurrences unless stated; Wilson intervals assume independent results.",
    }


def main() -> None:
    ws = load_workbook(PILOT / "private" / "verification.xlsx")["verification"]
    hdr = [c.value for c in ws[1]]
    rows = [dict(zip(hdr, [c.value for c in r])) for r in ws.iter_rows(min_row=2)]
    with open(PILOT / "private" / "verification.csv", encoding="utf-8-sig") as f:
        meta = {int(r["id"]): r for r in csv.DictReader(f)}
    for r in rows:
        r["statcheck"] = r["statcheck"] or ""
        r["kind"], r["pmcid"] = meta[int(r["id"])]["kind"], meta[int(r["id"])]["pmcid"]
    # statuses under the current package version (results.csv and the sheet keep the statuses at verification)
    current = {}
    for pmcid in {r["pmcid"] for r in rows}:
        text = (PILOT / "private" / "text" / f"{pmcid}.txt").read_text(encoding="utf-8")
        for found, res in check_text(text):
            current.setdefault((pmcid, " ".join(found.text.split())), res.status.value)
    for r in rows:
        r["statscrutiny_current"] = current.get((r["pmcid"], r["result"]), "not_extracted")
    blind_ws = load_workbook(PILOT / "private" / "blind_adjudication.xlsx")["adjudication"]
    bh = [c.value for c in blind_ws[1]]
    blind = {r["code"]: r for r in (dict(zip(bh, [c.value for c in x])) for x in blind_ws.iter_rows(min_row=2))}
    with open(PILOT / "private" / "blind_key.csv", encoding="utf-8") as f:
        code_of = {int(k["verification_id"]): k["code"] for k in csv.DictReader(f)}
    for r in rows:
        b = blind[code_of[int(r["id"])]]
        r["verdict_first"], r["extraction_first"] = r["verdict"], r["extraction_correct"]
        r["verdict"], r["extraction_correct"] = b["verdict"], b["extraction_correct"]
    missing = [r["id"] for r in rows if not r["verdict"] or not r["extraction_correct"]]
    if missing:
        raise SystemExit(f"verification incomplete for ids {missing}")

    with open(PILOT / "private" / "verified.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        w.writerows(rows)

    random_consistent = [r for r in rows if r["selected_because"] == "random consistent"]
    miss = Counter(r["verdict"] for r in random_consistent)
    by_kind = {k: dict(Counter(r["verdict"] for r in random_consistent if r["kind"] == k)) for k in ("test", "ci")}
    with open(PILOT / "private" / "results.csv", encoding="utf-8") as f:
        all_results = list(csv.DictReader(f))
    summary = {
        "verified_rows": len(rows),
        "reference": "second adjudication, tool outputs and earlier verdicts hidden",
        "agreement_first_vs_blinded": {"agree": sum(r["verdict_first"] == r["verdict"] for r in rows), "n": len(rows),
                                       "cohen_kappa": cohen_kappa([(r["verdict_first"], r["verdict"]) for r in rows]),
                                       "changed": [{"id": r["id"], "first": r["verdict_first"], "blinded": r["verdict"]}
                                                   for r in rows if r["verdict_first"] != r["verdict"]]},
        "extraction_correct": dict(Counter(r["extraction_correct"] for r in rows)),
        "verdicts": dict(Counter(r["verdict"] for r in rows)),
        "errors_found_total": sum(r["verdict"] == "error" for r in rows),
        "articles_with_verified_error": len({r["pmcid"] for r in rows if r["verdict"] == "error"}),
        "statscrutiny_0.2.0_inconsistent": precision(rows, lambda r: r["statscrutiny_prespecified"] == "inconsistent"),
        "statscrutiny_context_inconsistent": precision(rows, lambda r: r["statscrutiny"] == "inconsistent"),
        "statscrutiny_context_unresolved": precision(rows, lambda r: r["statscrutiny"] == "unresolved"),
        "current_version": __version__,
        "statscrutiny_current_inconsistent": precision(rows, lambda r: r["statscrutiny_current"] == "inconsistent"),
        "statcheck_error": precision(rows, lambda r: r["statcheck"] == "error"),
        "statcheck_error_not_flagged_by_statscrutiny": precision(
            rows, lambda r: r["statcheck"] == "error" and r["statscrutiny_prespecified"] != "inconsistent"),
        "random_consistent": {"n": len(random_consistent), "verdicts": dict(miss), "by_kind": by_kind,
                              "error_rate_ci95": wilson(miss["error"], len(random_consistent)),
                              "population_consistent_results": sum(r["statscrutiny"] == "consistent"
                                                                   for r in all_results)},
    }
    summary.update(extra_metrics(rows))
    (PILOT / "verification_summary.json").write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8",
                                                     newline="\n")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
