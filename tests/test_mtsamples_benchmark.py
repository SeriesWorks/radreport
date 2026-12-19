"""Verify the public scorecard without fetching reports or installing ML packages."""
import csv
import json
from pathlib import Path

import pytest

# Source distributions omit the repository-only benchmark fixtures.
if not (Path(__file__).parents[1] / "benchmarks").exists():
    pytest.skip("Requires the benchmark checkout", allow_module_level=True)

from benchmarks.mtsamples import LABELS, LABEL_SHA, evaluate, verify


def test_frozen_scores():
    verify(LABELS, LABEL_SHA)
    with LABELS.open(encoding="utf-8", newline="") as handle:
        labels = {r["id"]: r["label"] for r in csv.DictReader(handle)}
    path = Path(__file__).parents[1] / "benchmarks/results/mtsamples-090.json"
    results = json.loads(path.read_text(encoding="utf-8"))
    assert len(labels) == results["reports"] == 173
    assert set(results["unclear_as"]) == {"exclude", "negative", "positive"}
    for name, ids in results["positive_ids"].items():
        assert set(ids) <= labels.keys()
        assert len(ids) == len(set(ids))
        for mode, methods in results["unclear_as"].items():
            assert evaluate(labels, set(ids), mode) == methods[name]
    primary = results["unclear_as"]["exclude"]["radreport"]
    assert [primary[k] for k in ("tp", "fp", "fn", "tn")] == [14, 0, 6, 147]


def test_sensitivity_includes_both_called_and_uncalled_ambiguous_reports():
    labels = {"1": "yes", "2": "no", "3": "unclear", "4": "unclear"}
    calls = {"1", "3"}
    assert evaluate(labels, calls, "exclude")["f1"] == 1
    assert evaluate(labels, calls, "negative")["false_positive_ids"] == ["3"]
    assert evaluate(labels, calls, "positive")["false_negative_ids"] == ["4"]


def test_coverage_partitions_cohort_and_matches_scores():
    with LABELS.open(encoding="utf-8", newline="") as handle:
        labels = {r["id"]: r["label"] for r in csv.DictReader(handle)}
    root = Path(__file__).parents[1] / "benchmarks/results"
    called = set(json.loads((root / "mtsamples-090.json").read_text(encoding="utf-8"))["positive_ids"]["radreport"])
    groups = json.loads((root / "mtsamples-090-coverage.json").read_text(encoding="utf-8"))["groups"]
    ids = [key for group in groups.values() for key in group["ids"]]
    assert sorted(ids) == sorted(labels) and len(ids) == len(set(ids))
    for group in groups.values():
        positives = [k for k in group["ids"] if labels[k] == "yes"]
        assert group["tp"] == sum(k in called for k in positives)
        assert group["fn"] == len(positives) - group["tp"]
        assert group["fp"] == sum(k in called for k in group["ids"] if labels[k] == "no")
    assert groups["unscanned"]["tp"] == 0 and groups["unscanned"]["fn"] == 4


def test_coverage_rejects_incompatible_results(tmp_path, monkeypatch):
    from benchmarks import mtsamples

    monkeypatch.setattr(mtsamples, "inputs", lambda _: ({"1": "test"}, {"1": "yes"}))
    monkeypatch.setattr(mtsamples.radreport, "__version__", "0.9.0")
    path = tmp_path / "results.json"
    path.write_text('{"version":"0.8.1"}')
    with pytest.raises(ValueError, match="matching results"):
        mtsamples.coverage(None, path)
    path.write_text('{"version":"0.9.0","reports":1,"positive_ids":{"radreport":["2"]}}')
    with pytest.raises(ValueError, match="frozen cohort"):
        mtsamples.coverage(None, path)
