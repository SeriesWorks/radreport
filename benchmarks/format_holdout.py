"""Replay the 100 longer MTSamples entries with the installed RadReport."""
import csv
import io
import json
import sys
from pathlib import Path
from zipfile import ZipFile

import radreport

if __package__:
    from .mtsamples import ARCHIVE_SHA, verify
    from .followup import scores
else:
    from mtsamples import ARCHIVE_SHA, verify
    from followup import scores

HERE = Path(__file__).resolve().parent
ELIGIBLE = {"preamble", "findings", "impression", "recommendation", "addendum"}


def cohort(path):
    verify(path, ARCHIVE_SHA)
    seen = set()
    with ZipFile(path) as archive, archive.open("mtsamples.csv") as stream:
        for row in csv.DictReader(io.TextIOWrapper(stream, encoding="utf-8", newline="")):
            text = row["transcription"].strip()
            if row["medical_specialty"].strip() == "Radiology" and len(text) > 2000 and text not in seen:
                seen.add(text)
                yield row[""], text


def run(path):
    with (HERE / "format_labels.csv").open(encoding="utf-8") as stream:
        labels = {r["id"]: r["label"] for r in csv.DictReader(stream)}
    with (HERE / "mtsamples_labels.csv").open(encoding="utf-8") as stream:
        previous = {r["id"] for r in csv.DictReader(stream)}
    texts = dict(cohort(path))
    if len(texts) != 100 or labels.keys() != texts.keys() or previous.intersection(texts):
        raise ValueError("Unexpected or overlapping evaluation cohort")
    parser = radreport.ReportParser()
    extractor = radreport.RecommendationExtractor()
    calls, skipped = set(), set()
    for key, text in texts.items():
        report = extractor.extract(parser.parse(text))
        if not any(s.name in ELIGIBLE and s.raw_text.strip(" ,;|\t\r\n") for s in report.sections):
            skipped.add(key)
        if report.recommendations:
            calls.add(key)
        for item in report.recommendations + report.follow_up_candidates:
            if item.start is None or item.end is None or item.text != text[item.start:item.end]:
                raise ValueError(f"Evidence offset mismatch for {key}")
    yes = {k for k, label in labels.items() if label == "yes"}
    no = {k for k, label in labels.items() if label == "no"}
    return dict(version=radreport.__version__, total=len(texts),
                primary=scores(len(calls & yes), len(calls & no), len(yes - calls), len(no - calls)),
                positive_ids=sorted(calls), unscanned=sorted(skipped),
                missed=sorted(yes - calls), false_positives=sorted(calls & no),
                unclear=sorted(set(labels) - yes - no))


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1])), indent=2))
