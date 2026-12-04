"""Cross-check pvalues.py against the statcheck R package (skipped when R/statcheck is unavailable).

Same generator as scripts/compare_statcheck.py, 300 cases:
  * strict + two-tailed must match statcheck's error flag, except results our
    checker leaves `unresolved` because they fit a rounded Welch df;
  * the audit rule (lenient, tails unstated) must never flag a result statcheck accepts.
"""

import csv
import importlib.util
import subprocess
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("compare_statcheck", ROOT / "scripts" / "compare_statcheck.py")
cs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cs)


def _rscript():
    try:
        return cs.find_rscript()
    except SystemExit:
        return None


RSCRIPT = _rscript()
pytestmark = pytest.mark.skipif(RSCRIPT is None, reason="R not installed")


@pytest.fixture(scope="module")
def results(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("statcheck")
    rng = np.random.Generator(np.random.PCG64(cs.CASE_SEED + 1))
    cases = [cs.make_case(rng, i) for i in range(300)]
    txt, out = tmp / "cases.txt", tmp / "out.csv"
    txt.write_text("\n".join(c["text"] for c in cases) + "\n", encoding="utf-8")
    run = subprocess.run([RSCRIPT, str(cs.R_SCRIPT), str(txt), str(out)], capture_output=True, text=True)
    if run.returncode != 0:
        pytest.skip(f"statcheck not available: {run.stderr[-200:]}")
    with open(out, encoding="utf-8") as f:
        sc = {int(r["source"]): r["error"] == "TRUE" for r in csv.DictReader(f)}
    return cases, sc


def test_statcheck_extracts_every_case(results):
    cases, sc = results
    assert set(sc) == {c["id"] for c in cases}


def test_strict_two_tailed_matches_statcheck(results):
    cases, sc = results
    mismatches = []
    for c in cases:
        a = cs.ours(c, "two")["strict"]
        ours_flag = a.status.value == "inconsistent"
        if ours_flag != sc[c["id"]] and not (a.status.value == "unresolved" and sc[c["id"]]):
            mismatches.append((c["text"], a.status.value, a.reason))
    assert mismatches == []


def test_audit_rule_flags_subset_of_statcheck(results):
    cases, sc = results
    extra = [c["text"] for c in cases if cs.ours(c, None)["lenient"].status.value == "inconsistent" and not sc[c["id"]]]
    assert extra == []
