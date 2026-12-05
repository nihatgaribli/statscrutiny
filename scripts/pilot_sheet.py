"""Pilot, step 3: turn data/pilot/private/verification.csv into an Excel sheet for verification by hand.

Writes data/pilot/private/verification.xlsx (local only) with drop-down lists for the verdicts and an
instruction sheet. Usage: python scripts/pilot_sheet.py
"""

import csv
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

ROOT = Path(__file__).resolve().parents[1]
PRIVATE = ROOT / "data" / "pilot" / "private"
COLS = [("id", 5), ("selected_because", 18), ("stratum", 10), ("link", 22), ("result", 34), ("context", 80),
        ("statscrutiny_prespecified", 14), ("statscrutiny", 13), ("reason", 40), ("statcheck", 10),
        ("details", 30), ("extraction_correct", 12), ("verdict", 14), ("notes", 40)]
INSTRUCTIONS = [
    "Pilot: real məqalələrdə tapılan nəticələrin əl ilə yoxlanması",
    "",
    "Hər sətir bir nəticədir. Linkdən məqaləni açın (lazım olsa, Methods bölməsini də oxuyun) və iki sütunu doldurun:",
    "",
    "extraction_correct: 'yes' — nəticə (statistika, df, p) məqalədəki ilə eynidir; 'no' — parser səhv oxuyub.",
    "",
    "verdict:",
    "  error — çap olunmuş rəqəmlər həqiqətən bir-birinə uyğun gəlmir (məqalədəki bütün məlumatı nəzərə alaraq).",
    "  not an error — rəqəmlər düzgündür (məs. Methods-da Greenhouse-Geisser və ya Bonferroni düzəlişi yazılıb,",
    "                 birtərəfli test göstərilib) və ya parser nəticəni səhv oxuyub.",
    "  cannot tell — məqalədəki məlumat qərar üçün kifayət etmir.",
    "",
    "selected_because: niyə seçilib. 'random consistent' sətirləri buraxılmış xətaları tapmaq üçündür:",
    "  onlarda da verdict yazın (adətən 'not an error').",
    "",
    "statscrutiny_prespecified — 0.2.0 qaydaları; statscrutiny — sphericity / post hoc oxunuşları əlavə olunduqdan sonra.",
    "statcheck — statcheck 1.6.1-in nəticəsi (error / ok / not_extracted).",
    "",
    "notes — qısa izah (məs. 'GG correction stated in Methods', 'typo: upper limit 1.04?').",
]


def main() -> None:
    with open(PRIVATE / "verification.csv", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    wb = Workbook()
    ws = wb.active
    ws.title = "verification"
    ws.append([c for c, _ in COLS])
    for r in rows:
        ws.append([int(r["id"]) if c == "id" else r.get(c, "") for c, _ in COLS])
    head = PatternFill("solid", fgColor="DDDDDD")
    for i, (c, w) in enumerate(COLS, start=1):
        cell = ws.cell(row=1, column=i)
        cell.font, cell.fill = Font(bold=True), head
        ws.column_dimensions[cell.column_letter].width = w
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")
        link = row[3]
        if link.value:
            link.hyperlink, link.font = link.value, Font(color="0563C1", underline="single")
    n = len(rows) + 1
    letter = {c: ws.cell(row=1, column=i).column_letter for i, (c, _) in enumerate(COLS, start=1)}
    for col, options in (("verdict", '"error,not an error,cannot tell"'), ("extraction_correct", '"yes,no"')):
        dv = DataValidation(type="list", formula1=options, allow_blank=True)
        ws.add_data_validation(dv)
        dv.add(f"{letter[col]}2:{letter[col]}{n}")
        for r in range(2, n + 1):
            ws[f"{letter[col]}{r}"].fill = PatternFill("solid", fgColor="FFF2CC")
    ws.freeze_panes = "E2"
    ws.auto_filter.ref = f"A1:{letter['notes']}{n}"
    ins = wb.create_sheet("Təlimat", 0)
    for line in INSTRUCTIONS:
        ins.append([line])
    ins.column_dimensions["A"].width = 120
    ins["A1"].font = Font(bold=True, size=13)
    out = PRIVATE / "verification.xlsx"
    wb.save(out)
    print("wrote", out, "rows:", len(rows))


if __name__ == "__main__":
    main()
