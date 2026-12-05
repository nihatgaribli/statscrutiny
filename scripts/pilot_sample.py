"""Pilot on real articles, step 1: draw a reproducible random sample of open-access articles and get their text.

Two strata (Europe PMC, publication year 2024, open access, CC BY licence, full text available):
  psychology   journal Frontiers in Psychology (results usually in APA style)
  trials       publication type Randomized Controlled Trial (medical reporting style)

All matching identifiers are listed, shuffled with a fixed seed, and the first 100 per stratum whose full-text
XML can be retrieved are kept (articles without retrievable XML or body text are skipped in shuffled order).
The sample size was first set to 25 per stratum and raised to 100 after the first 36 downloaded texts showed that
most articles contain no extractable result; this was decided from counts only, before any result was verified,
and the first 25 remain a subset. The body text is extracted without tables, figures and their captions.

Outputs
  data/pilot/sample.csv           identifiers, journal, year, licence, title (public)
  data/pilot/private/text/*.txt   article body text (local only; git-ignored)

Usage: python scripts/pilot_sample.py
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import time
from concurrent.futures import ThreadPoolExecutor
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "pilot"
TEXT = OUT / "private" / "text"
SEED = 20261207
PER_STRATUM = 100
WORKERS = 6
API = "https://www.ebi.ac.uk/europepmc/webservices/rest"
COMMON = 'PUB_YEAR:2024 AND OPEN_ACCESS:y AND HAS_FT:y AND LICENSE:"cc by" AND SRC:MED'
STRATA = {
    "psychology": f'JOURNAL:"Frontiers in Psychology" AND {COMMON}',
    "trials": f'PUB_TYPE:"Randomized Controlled Trial" AND {COMMON}',
}
SKIP = {"table-wrap", "table-wrap-group", "fig", "fig-group", "table", "supplementary-material", "ref-list",
        "disp-formula", "graphic", "media"}


def get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "statscrutiny-pilot/0.2"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read()
        except Exception:  # noqa: BLE001 - retried, then re-raised
            if attempt == 2:
                raise
            time.sleep(2)
    raise RuntimeError("unreachable")


def all_hits(query: str) -> list[dict]:
    hits, cursor = [], "*"
    while True:
        params = urllib.parse.urlencode({"query": query, "format": "json", "pageSize": 1000,
                                         "resultType": "lite", "cursorMark": cursor})
        d = json.loads(get(f"{API}/search?{params}"))
        hits += d["resultList"]["result"]
        nxt = d.get("nextCursorMark")
        if not nxt or nxt == cursor or not d["resultList"]["result"]:
            return hits
        cursor = nxt
        time.sleep(.3)


def body_text(xml: bytes) -> str:
    root = ET.fromstring(xml)
    body = root.find(".//body")
    if body is None:
        return ""

    def walk(el) -> str:
        if el.tag in SKIP:
            return el.tail or ""
        inner = (el.text or "") + "".join(walk(c) for c in el)
        if el.tag in ("p", "title"):
            inner = inner.strip() + "\n\n"
        return inner + (el.tail or "")

    text = walk(body)
    return "\n".join(line.strip() for line in text.splitlines()).strip() + "\n"


def fetch_article(pmcid: str) -> str:
    path = TEXT / f"{pmcid}.txt"
    if path.exists():
        return path.read_text(encoding="utf-8")
    return body_text(get(f"{API}/{pmcid}/fullTextXML"))


def fetch_manifest() -> None:
    with (OUT / "sample.csv").open(encoding="utf-8", newline="") as manifest:
        rows = list(csv.DictReader(manifest))
    with ThreadPoolExecutor(WORKERS) as pool:
        for row, text in zip(rows, pool.map(fetch_article, (row["pmcid"] for row in rows)), strict=True):
            if len(text) != int(row["characters"]):
                raise ValueError(f"{row['pmcid']}: body length differs from the archived manifest")
            (TEXT / f"{row['pmcid']}.txt").write_text(text, encoding="utf-8")
    print(f"Loaded {len(rows)} articles from the fixed manifest.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--from-manifest", action="store_true", help="Fetch the archived IDs without resampling.")
    args = parser.parse_args()
    TEXT.mkdir(parents=True, exist_ok=True)
    if args.from_manifest:
        fetch_manifest()
        return
    rows = []
    for stratum, query in STRATA.items():
        hits = [h for h in all_hits(query) if h.get("pmcid")]
        hits = sorted({h["pmcid"]: h for h in hits}.values(), key=lambda h: h["pmcid"])
        random.Random(f"{SEED}-{stratum}").shuffle(hits)
        print(f"{stratum}: {len(hits)} candidates")
        kept = skipped = 0

        def fetch(h):
            try:
                return h, fetch_article(h["pmcid"]), None
            except Exception as e:  # noqa: BLE001
                return h, "", type(e).__name__

        with ThreadPoolExecutor(WORKERS) as pool:
            for i in range(0, len(hits), 2 * WORKERS):
                if kept == PER_STRATUM:
                    break
                for h, text, err in pool.map(fetch, hits[i:i + 2 * WORKERS]):   # results in shuffled order
                    if kept == PER_STRATUM:
                        break
                    if err or len(text) < 2000:
                        print("  skip", h["pmcid"], err or "no body text")
                        skipped += 1
                        continue
                    (TEXT / f"{h['pmcid']}.txt").write_text(text, encoding="utf-8")
                    kept += 1
                    rows.append({"stratum": stratum, "order": kept, "pmcid": h["pmcid"], "pmid": h.get("pmid", ""),
                                 "doi": h.get("doi", ""), "journal": h.get("journalTitle", ""),
                                 "year": h.get("pubYear", ""), "licence": "cc by", "title": h.get("title", ""),
                                 "characters": len(text)})
        print(f"  kept {kept}, skipped {skipped}")
    with open(OUT / "sample.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print("wrote", OUT / "sample.csv")


if __name__ == "__main__":
    main()
