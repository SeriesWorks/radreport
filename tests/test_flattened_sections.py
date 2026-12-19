"""Synthetic format probes. Offsets must always index the original input."""

import pytest

from radreport import CriticalFindingsDetector, RecommendationExtractor, ReportParser


def extract(text):
    return RecommendationExtractor().extract(ReportParser().parse(text))


@pytest.mark.parametrize("separator", [",", ", ", " ,\t", "|", "; ", "\r", "\n", "\r\n"])
@pytest.mark.parametrize("padding", ["", " ", "\t", ","])
def test_flattened_headings_keep_offsets(separator, padding):
    instruction = "Recommend CT in 3 months."
    text = separator.join([
        "\ufeffHISTORY: " + instruction, "FiNDinGs: Café, stable.",
        "Impression :" + padding + instruction, "Comparison: Obtain MRI in 5 months.",
    ])
    report = extract(text)
    assert [s.name for s in report.sections] == ["indication", "findings", "impression", "comparison"]
    assert report.findings_text == "Café, stable."
    assert report.impression == instruction
    item, = report.recommendations
    assert item.start == text.rindex(instruction)
    assert item.text == text[item.start:item.end] == instruction


def test_flattened_repeated_empty_and_negated_sections():
    text = ("History:,No symptoms.,Findings:,Impression:,No CT is needed.,"
            "Impression:,Recommend MRI in 6 months.,Addendum:,No ultrasound needed.")
    report = extract(text)
    assert not report.findings_text
    assert len(report.get_section("impression").source_ranges) == 2
    item, = report.recommendations
    assert item.modality == "MRI"
    assert text[item.start:item.end] == "Recommend MRI in 6 months."


def test_comma_inside_prose_is_not_a_heading():
    text = "Findings: Small nodule, history of asthma, comparison unavailable, follow-up advised."
    assert extract(text).findings_text == text[len("Findings: "):]


def test_flattened_history_and_technique_are_not_active_findings():
    text = "History:,Pneumothorax.,Technique:,Obtain CT in 6 months.,Impression:,Clear."
    report = extract(text)
    assert not report.recommendations
    assert not CriticalFindingsDetector().detect(report).critical_findings


def test_separate_instruction_after_flattened_negative_sentence():
    item, = extract("Findings:,No CT required.,Recommend MRI in six months.").recommendations
    assert item.text == "Recommend MRI in six months."


def test_long_malformed_separator_sequence():
    text = "HISTORY:" + ", " * 5000 + "IMPRESSION:,Recommend CT in 3 months."
    item, = extract(text).recommendations
    assert text[item.start:item.end] == item.text == "Recommend CT in 3 months."
