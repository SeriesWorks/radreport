import csv
import io
import json

import pytest

from radreport import RecommendationExtractor, ReportParser
from radreport.cli import main


@pytest.mark.parametrize("text", [
    "History: Recommend CT in 3 months.",
    "TECHNIQUE: CT.,COMPARISON:,Prior MRI.",
    "Comparison: Normal.\nFindings:\nImpression:",
    "History: Cough.,Findings:, ,Impression:,1. 2.",
    " , |,,History:,Cough.",
    "Findings: \t\n,,,|",
])
def test_no_eligible_text_is_not_a_negative(text):
    report = ReportParser().parse(text)
    assert report.follow_up_scanned is None
    assert "follow_up_scanned" not in report.to_dict()
    RecommendationExtractor().extract(report)
    assert report.follow_up_scanned is False
    assert report.to_dict()["follow_up_scanned"] is False
    assert not report.recommendations and not report.follow_up_candidates
    assert "follow_up_scanned" not in report.to_flat_dict()
    assert report.to_flat_dict(include_follow_up_review=True)["follow_up_scanned"] is False


def test_reextract_resets_status():
    report = ReportParser().parse("Normal.")
    extractor = RecommendationExtractor()
    assert extractor.extract(report).follow_up_scanned
    report.sections = []
    assert not extractor.extract(report).follow_up_scanned


@pytest.mark.parametrize("fmt", ["json", "csv", "followup-csv"])
def test_cli_reports_scan_coverage(fmt, tmp_path, capsys):
    paths = []
    for index, text in enumerate(["History: MRI.", "Clear.", "Findings:,Recommend CT in 6 months."]):
        path = tmp_path / str(index)
        path.write_text(text, encoding="utf-8")
        paths.append(str(path))
    main(paths + ["--recommend", "--format", fmt])
    data = capsys.readouterr().out
    if fmt == "json":
        assert [r["follow_up_scanned"] for r in json.loads(data)] == [False, True, True]
    elif fmt == "csv":
        assert [r["follow_up_scanned"] for r in csv.DictReader(io.StringIO(data))] == ["False", "True", "True"]
    else:
        rows = list(csv.DictReader(io.StringIO(data)))
        assert [r["kind"] for r in rows] == ["unscanned", "none_extracted", "recommendation"]
        assert rows[0]["review_reasons"] == "no_eligible_text"


def test_bad_utf8_and_empty_input_are_failures_not_unscanned(tmp_path, capsys):
    files = []
    for i, data in enumerate([b"\xff", b"   ", b"Indication: Pain", b"Normal."]):
        path = tmp_path / str(i)
        path.write_bytes(data)
        files.append(str(path))
    with pytest.raises(SystemExit) as exc:
        main(files + ["--format", "followup-csv", "--deidentify"])
    assert exc.value.code == 1
    rows = list(csv.DictReader(io.StringIO(capsys.readouterr().out)))
    assert [r["kind"] for r in rows] == ["failed", "failed", "unscanned", "none_extracted"]
