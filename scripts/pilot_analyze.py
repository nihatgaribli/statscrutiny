"""Pilot, step 4: summarise the hand verification of data/pilot/private/verification.xlsx.

Each selected result was verified by the author against the full article (extraction correct: yes/no;
verdict: error / not an error / cannot tell). This script computes, for statscrutiny 0.2.0 (pre-specified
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
          "statscrutiny", "statscrutiny_current", "statcheck", "extraction_correct", "verdict"]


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
    (PILOT / "verification_summary.json").write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8",
                                                     newline="\n")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
