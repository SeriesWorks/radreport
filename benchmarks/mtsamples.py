"""Reproduce the frozen external screen. See MTSAMPLES.md for inputs."""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
from zipfile import ZipFile

import radreport
if __package__:
    from .followup import FOLLOW_UP_WORD, load_references, parse_population, scores
else:
    from followup import FOLLOW_UP_WORD, load_references, parse_population, scores

LABELS = Path(__file__).with_name("mtsamples_labels.csv")
ARCHIVE_SHA = "a8f7cd38edae84bc0c6e9c524556bd5ed2d9289e62706670ceabc3f040ba095c"
OPENI_SHA = "cd7257716f7be4aaf46e55a9ea266b69095372a2f23dc0e19e32a95b0f02e2e6"
LABEL_SHA = "e3cd1ef3ac51748066d704bdff71c7be4b7742565aa335b5db80cfb9fc9a2870"


def verify(path, digest):
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError(f"Unexpected SHA-256 for {path.name}")


def inputs(archive):
    verify(archive, ARCHIVE_SHA)
    verify(LABELS, LABEL_SHA)
    texts, labels, seen = {}, {}, set()
    with ZipFile(archive) as source, source.open("mtsamples.csv") as stream:
        for row in csv.DictReader(io.TextIOWrapper(stream, encoding="utf-8", newline="")):
            text = row["transcription"].strip()
            if row["medical_specialty"].strip() != "Radiology" or not 0 < len(text) <= 2000:
                continue
            if text not in seen:
                texts[row[""]] = text
                seen.add(text)
    with LABELS.open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            key = row["id"]
            if key in labels or row["label"] not in ("yes", "no", "unclear"):
                raise ValueError(f"Invalid label row {key}")
            labels[key] = row["label"]
            if labels[key] != "no" and not 0 <= int(row["start"]) < int(row["end"]) <= len(texts[key]):
                raise ValueError(f"Invalid evidence bounds for {key}")
    if texts.keys() != labels.keys() or len(labels) != 173:
        raise ValueError("Report and reference IDs do not match the frozen cohort")
    return texts, labels


def train(path, test_texts):
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline

    verify(path, OPENI_SHA)
    population = parse_population(path)
    examples, targets, ids = [], [], set()
    for suffix in ("", "_additional", "_verification"):
        references, _ = load_references(f"openi_followup{suffix}_labels.csv")
        for key, ref in references.items():
            ids.add(key)
            examples.append(population[key][0])
            targets.append(ref.recommended)
    if len(ids) != 232 or len(examples) != 232 or sum(targets) != 119:
        raise ValueError("Unexpected Open-i training cohort")
    def normalize(text):
        return " ".join(text.lower().split())

    if set(map(normalize, examples)).intersection(map(normalize, test_texts)):
        raise ValueError("Exact normalized training/test overlap")
    model = make_pipeline(
        TfidfVectorizer(ngram_range=(1, 2)),
        LogisticRegression(C=1, max_iter=1000, random_state=0),
    )
    return model.fit(examples, targets)


def evaluate(labels, predicted, unclear):
    positive = {key for key, value in labels.items() if value == "yes"}
    uncertain = {key for key, value in labels.items() if value == "unclear"}
    eligible = set(labels)
    if unclear == "exclude":
        eligible -= uncertain
    elif unclear == "positive":
        positive |= uncertain
    calls = predicted & eligible
    fp, fn = calls - positive, positive - calls
    return dict(scores(len(calls & positive), len(fp), len(fn), len(eligible - calls - positive)),
                false_positive_ids=sorted(fp), false_negative_ids=sorted(fn))


def run(archive, openi):
    if radreport.__version__ != "0.9.0":
        raise ValueError("Use RadReport 0.9.0 for this frozen run")
    texts, labels = inputs(archive)
    model = train(openi, texts.values())
    calls = {key: set() for key in ("keyword", "logistic", "radreport", "including_candidates")}
    parser = radreport.ReportParser()
    extractor = radreport.RecommendationExtractor()
    predictions = model.predict(list(texts.values()))
    if len(predictions) != len(texts):
        raise ValueError("Incomplete baseline predictions")
    for key, text in texts.items():
        report = extractor.extract(parser.parse(text))
        if report.recommendations:
            calls["radreport"].add(key)
        if report.recommendations or report.follow_up_candidates:
            calls["including_candidates"].add(key)
        if FOLLOW_UP_WORD.search(text):
            calls["keyword"].add(key)
    calls["logistic"] = {key for key, flag in zip(texts, predictions) if flag}
    return {
        "version": radreport.__version__,
        "reports": len(labels),
        "positive_ids": {key: sorted(value) for key, value in calls.items()},
        "unclear_as": {
            mode: {key: evaluate(labels, value, mode) for key, value in calls.items()}
            for mode in ("exclude", "positive", "negative")
        },
    }


SCANNED = {"recommendation", "impression", "findings", "preamble", "addendum"}


def wilson(successes, total, z=1.959964):
    """95% Wilson score interval; post-hoc, not part of the frozen plan."""
    if not total:
        return None
    p = successes / total
    centre = (p + z * z / (2 * total)) / (1 + z * z / total)
    half = z * (p * (1 - p) / total + z * z / (4 * total * total)) ** 0.5 / (1 + z * z / total)
    return [round(centre - half, 3), round(centre + half, 3)]


def coverage(archive, results):
    """Post-hoc failure analysis: how much of each report the extractor reads.

    RecommendationExtractor only scans the sections in SCANNED. A report
    whose text lands entirely in other sections cannot produce a call.
    """
    texts, labels = inputs(archive)
    saved = json.loads(results.read_text(encoding="utf-8"))
    if saved["version"] != "0.9.0" or radreport.__version__ != saved["version"]:
        raise ValueError("Coverage requires RadReport 0.9.0 and matching results")
    called = set(saved["positive_ids"]["radreport"])
    if saved["reports"] != len(labels) or not called <= labels.keys():
        raise ValueError("Results do not match the frozen cohort")
    parser = radreport.ReportParser()
    groups = {}
    for key, text in texts.items():
        sections = parser.parse(text).sections
        read = any(s.name in SCANNED and s.raw_text.strip() for s in sections)
        group = groups.setdefault("scanned" if read else "unscanned", {"ids": [], "yes": 0, "no": 0, "unclear": 0})
        group["ids"].append(key)
        group[labels[key]] += 1
    for group in groups.values():
        positives = [k for k in group["ids"] if labels[k] == "yes"]
        negatives = [k for k in group["ids"] if labels[k] == "no"]
        tp = sum(k in called for k in positives)
        group.update(tp=tp, fn=len(positives) - tp, fp=sum(k in called for k in negatives),
                     recall_ci=wilson(tp, len(positives)))
        group["ids"].sort()
    tp = sum(g["tp"] for g in groups.values())
    fp = sum(g["fp"] for g in groups.values())
    positives = sum(g["yes"] for g in groups.values())
    return {"groups": groups, "overall_recall_ci": wilson(tp, positives),
            "overall_precision_ci": wilson(tp, tp + fp)}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("archive", type=Path)
    cli.add_argument("openi", type=Path, nargs="?")
    cli.add_argument("--coverage", type=Path, metavar="RESULTS",
                     help="Analyse section coverage for a saved results file instead of scoring")
    args = cli.parse_args()
    if args.coverage:
        print(json.dumps(coverage(args.archive, args.coverage), indent=2))
    elif args.openi:
        print(json.dumps(run(args.archive, args.openi), indent=2))
    else:
        cli.error("openi is required unless --coverage is given")
