"""Comparison must not change the measurements shown by the parser."""
import pytest

from radreport import ReportComparator, ReportParser


def compare(current, prior="Left lung nodule measures 10 mm."):
    parser = ReportParser()
    report = parser.parse(current)
    before = report.to_dict()
    result = ReportComparator().compare(report, parser.parse(prior))
    assert report.to_dict() == before
    return result


@pytest.mark.parametrize("sizes", [
    "5 mm, previously 10 mm", "5 mm (previously measuring 1 cm)",
    "previously 10 mm, now 5 mm", "5 x 4 mm compared with 10 x 7 mm",
    "decreased from 10 mm to 5 mm", "5 mm, prior size: 10 mm",
])
def test_prior_size_is_not_current(sizes):
    text = f"Left lung nodule {sizes}."
    row, = compare(text).comparisons
    assert (row.status, row.current_mm, row.delta_mm) == ("decreased", 5, -5)
    assert row.current_text == text


def test_both_reports_quote_history():
    row, = compare("Left lung nodule 12 mm, previously 9 mm.",
                   "Left lung nodule 9 mm, previously 14 mm.").comparisons
    assert (row.status, row.prior_mm, row.current_mm) == ("increased", 9, 12)


@pytest.mark.parametrize("phrase", ["unchanged", "stable", "persists", "unchanged (previously 10 mm)"])
def test_unmeasured_persistence(phrase):
    result = compare(f"Left lung nodule {phrase}.")
    row, = result.comparisons
    assert row.status == "unmeasured"
    assert row.prior_mm == 10
    assert row.current_mm is row.delta_mm is row.percent_change is None
    assert not result.has_progression
    assert result.to_dict()["status_counts"] == {"unmeasured": 1}


@pytest.mark.parametrize("text", ["Right lung nodule stable.", "Left lung nodule no longer persists.",
                                 "Left lung stable.", "Left lung mass unchanged."])
def test_do_not_infer_persistence(text):
    assert not compare(text).by_status("unmeasured")


def test_measured_pair_takes_priority():
    result = compare("Left lung nodule unchanged. Left lung nodule 10 mm.")
    assert result.status_counts() == {"stable": 1}


def test_ambiguous_mention_does_not_choose_between_nodules():
    result = compare("Left lung nodule stable.",
                     "Left lung upper nodule 9 mm. Left lung lower nodule 5 mm.")
    assert not result.by_status("unmeasured")


@pytest.mark.parametrize("text", [
    "Left lung nodule was 5 mm.",
    "Left lung nodule 5 mm (was 10 mm).",
    "Previously seen left lung nodule now measures 5 mm.",
    "Left lung nodule 5 mm, previously 5 mm.",
])
def test_past_tense_and_repeated_sizes(text):
    row, = compare(text).comparisons
    assert row.current_mm == 5
    assert row.status == "decreased"


@pytest.mark.parametrize("suffix", ["(10 mm previously)", "versus 10 mm on prior study",
                                    "vs. 10 mm", "(10 mm on prior CT)"])
def test_historical_suffixes(suffix):
    row, = compare(f"Left lung nodule now 5 mm {suffix}.").comparisons
    assert (row.status, row.current_mm) == ("decreased", 5)


def test_unsectioned_body_before_addendum():
    body = "Left lung nodule 5 mm."
    current = body + "\nAddendum: Recommend CT in 3 months."
    assert ReportParser().parse(current).findings_text == body
    assert compare(current).to_dict() == compare(body).to_dict()


def test_unrelated_negative_does_not_negate_persistence():
    row, = compare("Left lung nodule unchanged, no new abnormalities.").comparisons
    assert row.status == "unmeasured"
    assert row.current_text == "Left lung nodule unchanged"


def test_other_stable_finding_does_not_establish_persistence():
    result = compare("Left lung nodule resolved, stable right adrenal nodule.")
    assert not result.by_status("unmeasured")


def test_repeat_mention_and_unrelated_organ():
    prior = "Right renal cyst 12 mm."
    assert compare("Right renal cyst again seen.", prior).by_status("unmeasured")
    assert compare("Right renal cyst resolved. Stable liver cyst.", prior).by_status("resolved")
    assert compare("Right kidney cyst unchanged.", prior).by_status("unmeasured")
    assert not compare("Right renal mass unchanged.", prior).by_status("unmeasured")
