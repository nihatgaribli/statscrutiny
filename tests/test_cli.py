"""Command line interface."""

import csv
import io
import json

from statscrutiny.cli import main


def test_text_table(tmp_path, capsys):
    f = tmp_path / "a.txt"
    f.write_text("t(28) = 2.20, p = .036. F(2, 57) = 3.41, p = .40.", encoding="utf-8")
    assert main(["text", str(f)]) == 0
    out = capsys.readouterr().out
    assert "!! F(2, 57) = 3.41, p = .40" in out
    assert "consistent: 1, inconsistent: 1" in out


def test_text_json_and_fail_on_flag(tmp_path, capsys):
    f = tmp_path / "a.txt"
    f.write_text("F(2, 57) = 3.41, p = .40", encoding="utf-8")
    assert main(["text", str(f), "--format", "json", "--fail-on-flag"]) == 1
    rows = json.loads(capsys.readouterr().out)
    assert rows[0]["status"] == "inconsistent" and rows[0]["crosses_alpha"] is True


def test_csv_input(tmp_path, capsys):
    f = tmp_path / "r.csv"
    f.write_text("test,df1,df2,stat,comparator,p,df_method\n"
                 "t,28,,2.20,=,.036,\n"
                 "F,2,57,3.41,=,.40,\n"
                 "t,28,,2.20,=,.036,permutation\n", encoding="utf-8")
    assert main(["csv", str(f), "--format", "csv"]) == 0
    rows = list(csv.DictReader(io.StringIO(capsys.readouterr().out)))
    assert [r["status"] for r in rows] == ["consistent", "inconsistent", "unassessable"]
    assert rows[1]["result"] == "F(2,57) = 3.41, p = .40"


def test_only_flags(tmp_path, capsys):
    f = tmp_path / "a.txt"
    f.write_text("t(28) = 2.20, p = .036.", encoding="utf-8")
    main(["text", str(f), "--only-flags"])
    assert "no results found" in capsys.readouterr().out


def test_text_with_ci_results(tmp_path, capsys):
    f = tmp_path / "m.txt"
    f.write_text("The odds ratio was 1.50 (95% CI 1.10-2.05; P = .30).", encoding="utf-8")
    assert main(["text", str(f)]) == 0
    assert "unresolved" in capsys.readouterr().out
    assert main(["text", str(f), "--ci-same-test", "--fail-on-flag"]) == 1
