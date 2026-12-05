"""Pilot on real articles, step 2: check the sampled articles with statscrutiny and statcheck.

Reads data/pilot/sample.csv and the local texts written by pilot_sample.py. Every article is checked with
statscrutiny's defaults (check_text: lenient rule, tails as stated in the sentence, confidence intervals not
declared to share a test with their p-value) and with statcheck 1.6.1 (default settings) on the same text.

statscrutiny is run twice: with the historical 0.2.0 source and with
the readings added after the first pilot run (context_readings=True: sphericity-corrected F tests when the
article mentions a sphericity correction; adjusted p-values in post hoc or pairwise comparisons). Both are
reported (columns statscrutiny_prespecified and statscrutiny).

Outputs
  data/pilot/private/results.csv         one row per result found by either tool (local only)
  data/pilot/summary.json                counts by stratum and status (public)
  data/pilot/private/verification.csv    rows to verify by hand (local only): every inconsistent and unresolved
                                         result, every statcheck flag that statscrutiny does not raise, and a
                                         random sample of 50 consistent results (seed 20261208), with context
                                         and an empty verdict column

data/pilot/private/results.csv is the output at the time of verification (2026-12-05, statscrutiny
0.2.0 rules and the context readings); later rule changes are evaluated in pilot_analyze.py without
overwriting it.

Result-level files name individual articles next to their flags, so they stay local: flags are not
published before the authors have been contacted. Only data/pilot/summary.json (counts) is public.

Usage: python scripts/pilot_check.py --baseline-src PATH_TO_V020_SRC   (requires R and statcheck)
"""

from __future__ import annotations

import argparse
import csv
import importlib.util
import json
import random
import re
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from statscrutiny import check_text  # noqa: E402
from statscrutiny.extract import ReportedCI  # noqa: E402

spec = importlib.util.spec_from_file_location("compare_statcheck", ROOT / "scripts" / "compare_statcheck.py")
cs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cs)

OUT = ROOT / "data" / "pilot"
PRIVATE = OUT / "private"
TEXT = PRIVATE / "text"
SAMPLE_SEED = 20261208
N_CONSISTENT = 50
_NORM = str.maketrans({"−": "-", "–": "-", "—": "-", "²": "2", "χ": "chi"})


def decode_r_escapes(text: str) -> str:
    """Recover characters that R escapes in a non-UTF-8 locale."""
    return re.sub(r"<U\+([0-9A-Fa-f]{4,6})>", lambda match: chr(int(match[1], 16)), text)


def key(s: str) -> str:
    """Normalised form of a test result, to match statscrutiny and statcheck extractions."""
    s = decode_r_escapes(s).translate(_NORM).lower()
    s = re.sub(r"\s+", "", s)
    s = re.sub(r"[,;]", "", s)
    s = s.replace("chi2", "x2").replace("chi", "x").replace("x^2", "x2")
    s = re.sub(r"n=[\d,]+", "", s)
    return re.sub(r"(?<![\d.])0(\.\d)", r"\1", s)


def context(text: str, start: int, end: int, width: int = 220) -> str:
    a, b = max(0, start - width), min(len(text), end + width)
    return ("..." if a else "") + " ".join(text[a:b].split()) + ("..." if b < len(text) else "")


def run_statcheck(sample: list[dict]) -> dict[str, list[dict]]:
    lines = [" ".join((TEXT / f"{r['pmcid']}.txt").read_text(encoding="utf-8").split()) for r in sample]
    txt, raw = PRIVATE / "statcheck_input.txt", PRIVATE / "statcheck_raw.csv"
    txt.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    rscript = cs.find_rscript()
    subprocess.run([rscript, str(cs.R_SCRIPT), str(txt), str(raw)], check=True)
    nozero_script = ROOT / "scripts" / "statcheck_compare_nozero.R"
    nozero_raw = PRIVATE / "statcheck_raw_nozero.csv"
    subprocess.run([rscript, str(nozero_script), str(txt), str(nozero_raw)], check=True)
    out: dict[str, list[dict]] = defaultdict(list)
    with open(raw, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            row["raw"] = decode_r_escapes(row["raw"])
            out[sample[int(row["source"]) - 1]["pmcid"]].append(row)
    return out


def baseline_results(source: Path, texts: list[str]) -> list[dict[tuple[int, int], str]]:
    runner = """
import json
import sys
sys.path.insert(0, sys.argv[1])
from statscrutiny import __version__, check_text
if __version__ != "0.2.0":
    raise SystemExit(f"Expected statscrutiny 0.2.0, found {__version__}")
texts = json.loads(sys.stdin.buffer.read())
json.dump([[(m.start, m.end, r.status.value) for m, r in check_text(t)] for t in texts], sys.stdout)
"""
    result = subprocess.run([sys.executable, "-c", runner, str(source.resolve(strict=True))],
                            input=json.dumps(texts).encode("ascii"), capture_output=True, check=True)
    return [{(start, end): status for start, end, status in article} for article in json.loads(result.stdout)]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--baseline-src", type=Path, required=True, help="The src directory from Git tag v0.2.0.")
    args = parser.parse_args()
    with open(OUT / "sample.csv", encoding="utf-8") as f:
        sample = list(csv.DictReader(f))
    texts = [(TEXT / f"{article['pmcid']}.txt").read_text(encoding="utf-8") for article in sample]
    baseline = baseline_results(args.baseline_src, texts)
    sc = run_statcheck(sample)
    rows, private = [], []
    for art, text, pre in zip(sample, texts, baseline, strict=True):
        pmcid = art["pmcid"]
        sc_rows = {key(r["raw"]): r for r in sc.get(pmcid, [])}
        matched = set()
        current = check_text(text)
        if pre.keys() != {(found.start, found.end) for found, _ in current}:
            raise ValueError(f"{pmcid}: current and historical extraction sites differ")
        for found, res in current:
            is_ci = isinstance(found, ReportedCI)
            s = None if is_ci else sc_rows.get(key(found.text))
            if s is not None:
                matched.add(key(found.text))
            row = {"stratum": art["stratum"], "pmcid": pmcid, "kind": "ci" if is_ci else "test",
                   "result": " ".join(found.text.split()), "statscrutiny": res.status.value,
                   "statscrutiny_prespecified": pre[found.start, found.end],
                   "crosses_alpha": res.details.get("crosses_alpha", ""), "reason": res.reason,
                   "statcheck": "" if is_ci else ("not_extracted" if s is None else
                                                  ("error" if s["error"] == "TRUE" else "ok")),
                   "statcheck_decision_error": "" if s is None else s["decision_error"]}
            rows.append(row)
            private.append(row | {"context": context(text, found.start, found.end),
                                  "details": json.dumps({k: v for k, v in res.details.items()
                                                         if k in ("recomputed", "reported_set", "recomputed_p",
                                                                  "parts", "interpretations")})})
        for k, s in sc_rows.items():
            if k not in matched:
                row = {"stratum": art["stratum"], "pmcid": pmcid, "kind": "test", "result": s["raw"],
                       "statscrutiny": "not_extracted", "statscrutiny_prespecified": "not_extracted",
                       "crosses_alpha": "", "reason": "",
                       "statcheck": "error" if s["error"] == "TRUE" else "ok",
                       "statcheck_decision_error": s["decision_error"]}
                rows.append(row)
                i = " ".join(text.split()).find(s["raw"])
                private.append(row | {"context": context(" ".join(text.split()), max(i, 0), max(i, 0) + len(s["raw"]))
                                      if i >= 0 else "", "details": ""})

    fields = list(rows[0])
    with open(PRIVATE / "results.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)

    flagged = ("inconsistent", "unresolved")
    # Keep the historical selection independent of later changes to the checker.
    to_verify = [r for r in private if r["statscrutiny_prespecified"] in flagged or r["statcheck"] == "error"]
    consistent = [r for r in private if r["statscrutiny_prespecified"] == "consistent" and r["statcheck"] != "error"]
    to_verify += random.Random(SAMPLE_SEED).sample(consistent, min(N_CONSISTENT, len(consistent)))
    for i, r in enumerate(to_verify, start=1):
        r["id"] = i
        r["link"] = f"https://europepmc.org/article/PMC/{r['pmcid']}"
        if r["statscrutiny_prespecified"] in flagged:
            r["selected_because"] = "statscrutiny " + r["statscrutiny_prespecified"]
        else:
            r["selected_because"] = "statcheck error only" if r["statcheck"] == "error" else "random consistent"
        r["verdict"] = ""
        r["notes"] = ""
    vfields = ["id", "selected_because", "stratum", "pmcid", "link", "kind", "result", "context",
               "statscrutiny_prespecified", "statscrutiny",
               "reason", "crosses_alpha", "statcheck", "details", "verdict", "notes"]
    with open(PRIVATE / "verification.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=vfields, extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        w.writerows(to_verify)

    summary: dict = {"articles": Counter(a["stratum"] for a in sample), "by_stratum": {}}
    for stratum in ("psychology", "trials"):
        rs = [r for r in rows if r["stratum"] == stratum]
        arts = [a["pmcid"] for a in sample if a["stratum"] == stratum]
        summary["by_stratum"][stratum] = {
            "articles_with_any_result": len({r["pmcid"] for r in rs if r["statscrutiny"] != "not_extracted"}),
            "test_results": dict(Counter(r["statscrutiny"] for r in rs if r["kind"] == "test")),
            "test_results_prespecified": dict(Counter(r["statscrutiny_prespecified"] for r in rs
                                                      if r["kind"] == "test")),
            "ci_results": dict(Counter(r["statscrutiny"] for r in rs if r["kind"] == "ci")),
            "statcheck_results": dict(Counter(r["statcheck"] for r in rs if r["kind"] == "test")),
            "articles": len(arts),
        }
    summary["articles"] = dict(summary["articles"])
    summary["to_verify"] = dict(Counter(r["selected_because"] for r in to_verify))
    (OUT / "summary.json").write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
