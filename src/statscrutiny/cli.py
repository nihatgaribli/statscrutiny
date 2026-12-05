"""Command line interface.

    statscrutiny text article.txt [more.txt ...]   find APA-style results and estimates with CIs in text, check them
    statscrutiny csv results.csv                    check one result per CSV row

CSV columns (header required; only `test`, `stat` and `p` or comparator `ns` are
mandatory): test, stat, p, comparator, df1, df2, n, tails, adjusted, df_method.
Use '-' to read from standard input. Output: a table (default), CSV or JSON.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

from . import __version__
from .extract import check_text
from .pvalues import check_pvalue
from .result import CheckResult

FIELDS = ["source", "location", "result", "status", "crosses_alpha", "reason"]


def _read(path: str) -> str:
    if path == "-":
        return sys.stdin.read()
    return Path(path).read_text(encoding="utf-8", errors="replace")


def _row(source: str, location: str, result: str, res: CheckResult) -> dict:
    return {"source": source, "location": location, "result": result, "status": res.status.value,
            "crosses_alpha": res.details.get("crosses_alpha", ""), "reason": res.reason}


def _truthy(v: str | None) -> bool:
    return str(v or "").strip().lower() in {"1", "true", "yes", "y"}


def _rows_text(args) -> list[dict]:
    rows = []
    for path in args.files:
        for rep, res in check_text(_read(path), alpha=args.alpha, mode=args.mode, tails=args.tails,
                                   ci_same_test=args.ci_same_test, ci_distribution=args.ci_distribution):
            rows.append(_row(path, f"char {rep.start}", rep.text, res))
    return rows


def _rows_csv(args) -> list[dict]:
    rows = []
    for path in args.files:
        reader = csv.DictReader(_read(path).splitlines())
        for i, rec in enumerate(reader, start=2):
            g = {k.strip().lower(): (v.strip() if isinstance(v, str) else v) for k, v in rec.items() if k}
            empty = lambda k: g.get(k) or None  # noqa: E731
            res = check_pvalue(g.get("test", ""), g.get("stat", ""), empty("p"), g.get("comparator") or "=",
                               empty("df1"), empty("df2"), empty("n"),
                               tails=args.tails or empty("tails"), adjusted=_truthy(g.get("adjusted")),
                               alpha=args.alpha, mode=args.mode, df_method=empty("df_method"))
            label = f"{g.get('test', '')}({','.join(x for x in (g.get('df1'), g.get('df2')) if x)}) = " \
                    f"{g.get('stat', '')}, p {g.get('comparator') or '='} {g.get('p') or ''}".strip()
            rows.append(_row(path, f"line {i}", label, res))
    return rows


def _print(rows: list[dict], fmt: str, out) -> None:
    if fmt == "json":
        json.dump(rows, out, indent=1, ensure_ascii=False)
        out.write("\n")
    elif fmt == "csv":
        w = csv.DictWriter(out, fieldnames=FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    else:
        if not rows:
            out.write("no results found\n")
            return
        width = min(max(len(r["result"]) for r in rows), 48)
        for r in rows:
            mark = "!!" if r["status"] == "inconsistent" else "  "
            out.write(f"{mark} {r['result'][:width]:<{width}}  {r['status']:<12}  {r['reason']}\n")
        counts: dict[str, int] = {}
        for r in rows:
            counts[r["status"]] = counts.get(r["status"], 0) + 1
        out.write("\n" + ", ".join(f"{k}: {v}" for k, v in sorted(counts.items())) + "\n")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="statscrutiny", description="Conservative consistency checks for reported "
                                                                  "statistics.")
    ap.add_argument("--version", action="version", version=f"statscrutiny {__version__}")
    sub = ap.add_subparsers(dest="command", required=True)
    for name, help_ in (("text", "find APA-style results in plain-text files and check them"),
                        ("csv", "check one result per row of CSV files")):
        p = sub.add_parser(name, help=help_)
        p.add_argument("files", nargs="+", help="input files ('-' for standard input)")
        p.add_argument("--format", choices=["table", "csv", "json"], default="table")
        p.add_argument("--mode", choices=["lenient", "strict"], default="lenient",
                       help="lenient: rounding or truncation (default); strict: round-to-nearest only")
        p.add_argument("--tails", choices=["one", "two"], default=None,
                       help="number of tails for t, z, r (default: as stated, else both accepted)")
        p.add_argument("--alpha", type=float, default=0.05)
        p.add_argument("--only-flags", action="store_true", help="print inconsistent results only")
        if name == "text":
            p.add_argument("--ci-same-test", action="store_true",
                           help="declare that each CI and its p-value come from the same Wald-type test")
            p.add_argument("--ci-distribution", choices=["z"], default=None,
                           help="recompute p from each CI with the normal distribution (needs --ci-same-test)")
        p.add_argument("--fail-on-flag", action="store_true", help="exit with status 1 if anything is inconsistent")
    args = ap.parse_args(argv)
    rows = _rows_text(args) if args.command == "text" else _rows_csv(args)
    if args.only_flags:
        rows = [r for r in rows if r["status"] == "inconsistent"]
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    _print(rows, args.format, sys.stdout)
    if args.fail_on_flag and any(r["status"] == "inconsistent" for r in rows):
        return 1
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
