import base64
from datetime import datetime, timedelta, timezone

import pytest

from radreport import FHIRExporter, ReportParser


@pytest.mark.parametrize("field", ["patient_id", "report_id"])
@pytest.mark.parametrize("value", ["", "bad id", "id\n", "Patient/123", "a_b", "Ü", "x"*65, 123])
def test_invalid_id(field, value):
    with pytest.raises(ValueError, match=field):
        FHIRExporter().export(ReportParser().parse("Normal."), **{field: value})


def test_issued_requires_timezone():
    with pytest.raises(ValueError, match="issued_dt"):
        FHIRExporter().export(ReportParser().parse("Normal."), issued_dt=datetime(2026, 1, 1))


def test_export_preserves_instant_and_source():
    source = "Findings:   \nImpression: Normal."
    issued = datetime(2026, 1, 1, tzinfo=timezone(timedelta(hours=5, minutes=30)))
    obj = FHIRExporter().export(ReportParser().parse(source), patient_id="Pt.1-A",
                                report_id="a"*64, issued_dt=issued)
    assert obj["issued"] == "2025-12-31T18:30:00+00:00"
    assert obj["subject"]["reference"] == "Patient/Pt.1-A"
    assert obj["id"] == "a"*64
    section, = obj["extension"]
    assert section["extension"][0]["valueString"] == "impression"
    assert base64.b64decode(obj["presentedForm"][0]["data"]).decode() == source


def test_no_empty_extension_list():
    assert "extension" not in FHIRExporter().export(ReportParser().parse("Findings:"))
