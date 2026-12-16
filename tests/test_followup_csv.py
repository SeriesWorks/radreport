import csv
import io

import pytest

from radreport.cli import main


def test_followup_csv_accounts_for_every_input(tmp_path, capsys):
    source = tmp_path / "input.txt"
    text = "Findings: café.\nImpression: Obtain CT in two months and MRI in three months."
    source.write_bytes(("\ufeff" + text.replace("\n", "\r\n")).encode())
    negative = tmp_path / "negative.txt"
    negative.write_text("No follow-up imaging is needed.")
    unclear = tmp_path / "unclear.txt"
    unclear.write_text("Impression: Consider complementary studies if warranted.")
    with pytest.raises(SystemExit) as exc:
        main([str(source), str(tmp_path / "missing"), str(negative), str(unclear),
              "--format", "followup-csv"])
    assert exc.value.code == 1
    rows = list(csv.DictReader(io.StringIO(capsys.readouterr().out)))
    assert [r["input_index"] for r in rows] == list("11234")
    assert [r["kind"] for r in rows] == ["recommendation", "recommendation", "failed",
                                           "none_extracted", "candidate"]
    assert [r["modality"] for r in rows[:2]] == ["CT", "MRI"]
    assert [text[int(r["start"]):int(r["end"])] for r in rows[:2]] == [
        "Obtain CT in two months", "MRI in three months."]
    assert "imaging_uncertain" in rows[-1]["review_reasons"]


def test_all_failed_still_writes_rows(tmp_path, capsys):
    with pytest.raises(SystemExit) as exc:
        main([str(tmp_path / "private.txt"), "--deidentify", "--format", "followup-csv"])
    assert exc.value.code == 1
    captured = capsys.readouterr()
    assert "private.txt" not in captured.out + captured.err
    assert "report-1,failed" in captured.out
