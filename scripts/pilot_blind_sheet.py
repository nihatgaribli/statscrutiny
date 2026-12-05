"""Pilot, step 3b: blinded re-adjudication sheet.

The first verification sheet (data/pilot/private/verification.xlsx) showed the tools' statuses. The paper
compares the author's two adjudications. Separately generated AI ratings were excluded. For the author's
second adjudication, this script writes the same 87 results in a
new random order (seed 20261209) under neutral codes, without any tool status, reason or earlier label. For
test results, the p-value computed at face value from the printed statistic and df (two-tailed for t, z and r;
upper tail for F and chi-square; no rounding interval) is shown as a calculation aid.

Outputs (local only)
  data/pilot/private/blind_adjudication.xlsx   to be filled in by the author
  data/pilot/private/blind_key.csv             code -> original verification id (do not open while adjudicating)
  data/pilot/private/verification_initial_labels.xlsx   untouched copy of the first sheet

Usage: python scripts/pilot_blind_sheet.py
"""

from __future__ import annotations

import csv
import math
import random
import shutil
import sys
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from statscrutiny import extract_results  # noqa: E402

PRIVATE = ROOT / "data" / "pilot" / "private"
SEED = 20261209
COLS = [("code", 7), ("article_link", 24), ("kind", 7), ("result", 36), ("context", 90),
        ("computed_p_face_value", 14), ("extraction_correct", 12), ("verdict", 14), ("notes", 40)]
INSTRUCTIONS = [
    "Pilot: kor (blinded) yenidən qiymətləndirmə",
    "",
    "Bu cədvəldə alətlərin qərarları və əvvəlki etiketlər yoxdur. Sətirlər qarışıq sıradadır.",
    "Qiymətləndirmə bitənə qədər köhnə verification.xlsx faylını və blind_key.csv-ni açmayın.",
    "",
    "Hər sətir üçün məqaləni linkdən açın, nəticəni mətndə tapın və Methods bölməsini də oxuyun",
    "(məs. Greenhouse-Geisser, Bonferroni, birtərəfli test, CI hesablama üsulu).",
    "",
    "extraction_correct: yes — 'result' sütunu məqalədəki rəqəmlərlə eynidir; no — fərqlidir.",
    "",
    "verdict:",
    "  error — çap olunmuş rəqəmlər tam məqalə nəzərə alınanda birlikdə düz ola bilməz",
    "          (məs. p statistikadan və df-dən heç bir yuvarlaqlaşdırma ilə alınmır; qiymətləndirmə öz CI-sindən kənardadır).",
    "  not an error — rəqəmlər uyğun gəlir və ya fərqi məqalədə yazılan düzəliş/üsul izah edir.",
    "                 Rəqəm baxımından uyğun olan üslub fərqləri (məs. 'p = 0.000') xəta deyil.",
    "  cannot tell — məqalədəki məlumat qərar üçün kifayət etmir (məs. CI üsulu göstərilməyib).",
    "",
    "computed_p_face_value: çap olunmuş statistika və df ilə hesablanmış p (yuvarlaqlaşdırma intervalı nəzərə alınmadan).",
    "  Yalnız köməkçidir: yuvarlaqlaşdırma kiçik fərqləri izah edə bilər.",
    "",
    "notes: qısa izah (məs. 'GG stated in 2.4', 'CI method not stated'). Başlama və bitmə vaxtını da yazın.",
]


def face_value_p(result: str) -> str:
    found = extract_results(result)
    if not found:
        return ""
    r = found[0]
    try:
        x = abs(float(r.stat))
        if r.test == "t":
            p = 2 * stats.t.sf(x, float(r.df1))
        elif r.test == "z":
            p = 2 * stats.norm.sf(x)
        elif r.test == "r":
            df = float(r.df1)
            p = 2 * stats.t.sf(x * math.sqrt(df / (1 - x * x)), df) if x < 1 else 0.0
        elif r.test == "F":
            p = stats.f.sf(float(r.stat), float(r.df1), float(r.df2)) if float(r.stat) >= 0 else float("nan")
        else:
            p = stats.chi2.sf(x, float(r.df1))
    except (TypeError, ValueError):
        return ""
    return "" if math.isnan(p) else f"{p:.4g}"


def main() -> None:
    first = PRIVATE / "verification.xlsx"
    keep = PRIVATE / "verification_initial_labels.xlsx"
    if not keep.exists():
        shutil.copy2(first, keep)
    with open(PRIVATE / "verification.csv", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    order = list(range(len(rows)))
    random.Random(SEED).shuffle(order)
    wb = Workbook()
    ws = wb.active
    ws.title = "adjudication"
    ws.append([c for c, _ in COLS])
    key = []
    for n, idx in enumerate(order, start=1):
        r = rows[idx]
        code = f"B{n:02d}"
        key.append({"code": code, "verification_id": r["id"]})
        ws.append([code, r["link"], r["kind"], r["result"], r["context"],
                   face_value_p(r["result"]) if r["kind"] == "test" else "", "", "", ""])
    head = PatternFill("solid", fgColor="DDDDDD")
    for i, (_, w) in enumerate(COLS, start=1):
        cell = ws.cell(row=1, column=i)
        cell.font, cell.fill = Font(bold=True), head
        ws.column_dimensions[cell.column_letter].width = w
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")
        row[1].hyperlink, row[1].font = row[1].value, Font(color="0563C1", underline="single")
    n = len(rows) + 1
    for col, options in (("H", '"error,not an error,cannot tell"'), ("G", '"yes,no"')):
        dv = DataValidation(type="list", formula1=options, allow_blank=True)
        ws.add_data_validation(dv)
        dv.add(f"{col}2:{col}{n}")
        for r in range(2, n + 1):
            ws[f"{col}{r}"].fill = PatternFill("solid", fgColor="FFF2CC")
    ws.freeze_panes = "E2"
    ins = wb.create_sheet("Təlimat", 0)
    for line in INSTRUCTIONS:
        ins.append([line])
    ins.column_dimensions["A"].width = 125
    ins["A1"].font = Font(bold=True, size=13)
    wb.save(PRIVATE / "blind_adjudication.xlsx")
    with open(PRIVATE / "blind_key.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["code", "verification_id"], lineterminator="\n")
        w.writeheader()
        w.writerows(key)
    print("wrote", PRIVATE / "blind_adjudication.xlsx", len(rows), "rows; initial labels kept in", keep.name)


if __name__ == "__main__":
    main()
