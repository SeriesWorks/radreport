"""Addenda retain their own evidence locations."""
import pytest

from radreport import CriticalFindingsDetector, RecommendationExtractor, ReportParser


@pytest.mark.parametrize("header", ["\nAddendum:", "\r\nADDENDA\r\n", " Addendum:"])
def test_separate_addendum(header):
    text = "Impression: Clear." + header + " Pneumothorax. Recommend CT in 3 months."
    report = ReportParser().parse(text)
    assert report.impression == "Clear."
    assert [s.name for s in report.sections] == ["impression", "addendum"]
    CriticalFindingsDetector().detect(report)
    assert report.critical_findings
    RecommendationExtractor().extract(report)
    item, = report.recommendations
    assert item.section == "addendum"
    assert "Recommend CT in 3 months" in text[item.start:item.end]


def test_repeated_addenda_keep_distinct_spans():
    text = "Impression: See addendum.\nAddendum: Recommend CT in 3 months.\nAddendum: Recommend MRI in 6 months."
    report = ReportParser().parse(text)
    assert len(report.get_section("addendum").source_ranges) == 2
    RecommendationExtractor().extract(report)
    assert [text[r.start:r.end].rstrip(".") for r in report.recommendations] == [
        "Recommend CT in 3 months", "Recommend MRI in 6 months"
    ]
