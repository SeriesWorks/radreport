"""Regression cases from the 0.8.0 quality audit. All inputs are synthetic."""
import csv
import io

import pytest

from radreport import CriticalFindingsDetector, Deidentifier, RecommendationExtractor, ReportParser
from radreport.cli import main


@pytest.mark.parametrize("name", [
    "Dr. Jane Smith", "Mr. Alan Brown", "Ms. Jane Example", "Prof. Alex Green",
    "Dr. Jane Q. Example", "Dr. J. Example", "Dr. Jane Smith-Jones", "Dr. O'Neil",
])
def test_titled_name_redaction_covers_whole_tokens(name):
    source = f"Called {name}. Nodule is 6 mm."
    result = Deidentifier().deidentify(source)
    assert result.text == "Called [NAME]. Nodule is 6 mm."
    span, = result.redactions
    assert span.original == name == source[span.start:span.end]


@pytest.mark.parametrize(("text", "expected"), [
    ("MRN: AB1234567", "[MRN]"),
    ("Accession No. 12345678", "[ACCESSION]"),
    ("DOB: 1980/01/01", "DOB: [DATE]"),
    ("Phone: (202)555-0100", "Phone: [PHONE]"),
    ("MRN: 12345678    Name: Jane Example", "[MRN]    Name: [NAME]"),
    ("Name: Jane Example\tMRN: 12345678", "Name: [NAME]\t[MRN]"),
    ("Dr. Smith\nFindings: Clear.", "[NAME]\nFindings: Clear."),
])
def test_identifier_formats_and_field_boundaries(text, expected):
    assert Deidentifier().deidentify(text).text == expected


@pytest.mark.parametrize(("first", "second"), [
    ("CT", "MRI"), ("MRI", "CT"), ("CT", "US"), ("MRI", "US"),
])
def test_independent_and_shared_plans(first, second):
    positive = f"{second} in 6 months is recommended."
    directive = f"Recommend {first} in 6 months"
    for text, expected in [
        (f"No {first} follow-up is indicated and {positive}", [(second, positive)]),
        (f"{directive} and {second} in 3 months is not required.", [(first, directive)]),
        (f"Do not obtain {first} in 3 months and {second} in 6 months.", []),
        (f"{first} in 3 months and {second} in 6 months are not needed.", []),
    ]:
        report = RecommendationExtractor().extract(ReportParser().parse(text))
        assert [(item.modality, text[item.start:item.end]) for item in report.recommendations] == expected
        assert all(item.interval == "6 months" for item in report.recommendations)
        assert not report.follow_up_candidates


@pytest.mark.parametrize("text", [
    "Repeat CT in 3 months is no longer recommended.",
    "Follow-up CT in 3 months has been cancelled.",
    "CT in 3 months was recommended but is no longer needed.",
    "No CT in 3 months.",
])
def test_withdrawn_plan_is_not_active(text):
    report = RecommendationExtractor().extract(ReportParser().parse(text))
    assert not report.recommendations and not report.follow_up_candidates


def test_replacement_plan_survives_cancellation():
    text = "CT in 3 months was canceled, but obtain MRI in 2 weeks."
    item, = RecommendationExtractor().extract(ReportParser().parse(text)).recommendations
    assert (item.modality, item.interval) == ("MRI", "2 weeks")


def test_mixed_instruction_csv_preserves_only_positive_evidence(tmp_path, capsys):
    path = tmp_path / "mixed.txt"
    text = "No CT follow-up is indicated and MRI in 6 months is recommended."
    path.write_text(text, encoding="utf-8")
    main([str(path), "--format", "followup-csv"])
    row, = csv.DictReader(io.StringIO(capsys.readouterr().out))
    assert (row["kind"], row["modality"], row["interval"]) == ("recommendation", "MRI", "6 months")
    assert text[int(row["start"]):int(row["end"])] == "MRI in 6 months is recommended."


@pytest.mark.parametrize(("text", "negated"), [
    ("No change in small pneumothorax.", False),
    ("No significant interval change in pneumothorax.", False),
    ("No effusion, but a small pneumothorax is present.", False),
    ("No effusion; pneumothorax present.", False),
    ("No effusion, pneumothorax or consolidation.", True),
    ("Pneumothorax is not seen.", True),
    ("Pneumothorax no longer present.", True),
    ("Pneumothorax cannot be ruled out.", False),
    ("No effusion, cannot exclude small pneumothorax.", False),
    ("No effusion, possible pneumothorax.", False),
    ("No change in size. No pneumothorax.", True),
    ("Pneumothorax is not seen. New pneumothorax present.", False),
])
def test_critical_assertion_scope(text, negated):
    report = CriticalFindingsDetector().detect(ReportParser().parse(text))
    item, = [f for f in report.critical_findings if f.term == "pneumothorax"]
    assert item.negated is negated


def test_indication_only_is_not_an_active_finding():
    report = ReportParser().parse("INDICATION: Rule out pulmonary embolism.")
    assert not CriticalFindingsDetector().detect(report).critical_findings


def test_stability_does_not_cancel_a_separate_negated_list():
    report = ReportParser().parse("No change in symptoms, consolidation or pneumothorax.")
    findings = CriticalFindingsDetector().detect(report).critical_findings
    assert len(findings) == 2 and all(f.negated for f in findings)


@pytest.mark.parametrize(("text", "expected"), [
    ("There are 2 in the right lung.", []),
    ("Three lesions, 2 in segment VI and 1 in segment VII.", []),
    ("Nodules, 3 in total.", []),
    ("Length 2 in.", [[50.8]]),
    ("Measures 2 in diameter.", [[50.8]]),
    ("Size 2 x 3 in.", [[50.8, 76.2]]),
    ("Left nodule 5 mm. Right nodule 5 mm.", [[5.0], [5.0]]),
    ("Mass measures 1.2 × 0.8 cm.", [[12.0, 8.0]]),
])
def test_measurement_mentions(text, expected):
    report = ReportParser().parse(text)
    assert [m.dimensions_mm for m in report.all_measurements] == expected
    assert report.to_flat_dict()["measurement_count"] == len(expected)


@pytest.mark.parametrize("text", [
    "No CT follow-up is indicated and MRI is recommended.",
    "Do not obtain CT in 3 months and MRI is recommended.",
    "CT has been canceled and MRI is recommended.",
])
def test_second_explicit_plan_without_interval(text):
    report = RecommendationExtractor().extract(ReportParser().parse(text))
    item, = report.recommendations
    assert (item.modality, item.interval) == ("MRI", None)
    assert "interval_unspecified" in item.review_reasons


def test_adjacent_header_is_not_part_of_titled_name():
    text = "Dr. Smith    Name: Jane Example"
    assert Deidentifier().deidentify(text).text == "[NAME]    Name: [NAME]"


def test_colon_after_surname_does_not_expose_the_name():
    assert Deidentifier().deidentify("Dr. Jane Smith: advised CT.").text == "[NAME]: advised CT."


@pytest.mark.parametrize(("text", "expected"), [
    ("No CT evidence of malignancy, recommend MRI in 3 months.", "MRI"),
    ("Recommend CT in 6 months and MRI is not required.", "CT"),
])
def test_negative_observation_and_independent_instruction(text, expected):
    report = RecommendationExtractor().extract(ReportParser().parse(text))
    item, = report.recommendations
    assert item.modality == expected
