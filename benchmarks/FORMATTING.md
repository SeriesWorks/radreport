# Follow-up detection in longer transcriptions

## Frozen protocol

Use the same MTSamples archive as the [short report evaluation](MTSAMPLES.md).
Take the first occurrence of each distinct trimmed Radiology text longer
than 2,000 characters. The 100 source IDs are disjoint from the previous 173.
Keep the original formatting and supply no modality. No text is redistributed.

The [labels](format_labels.csv) were frozen before scoring or changing the
parser. One AI reviewer screened action phrases and selected surrounding
passages. Some phrases had been visible during earlier data exploration.
These are provisional labels on a fresh scoring cohort, without independent
adjudication or a guarantee of detecting every positive. This small sample
includes long case histories and procedure notes and is unsuitable for
estimating clinical accuracy.

A positive explicitly proposes or orders future imaging, including conditional
imaging and echocardiography. Exclude indications, historical or completed
exams and non-imaging care. Exclude ambiguous reassessment or scheduled
study references (1599, 1639, 1640, 1644) from binary metrics. Compare
nonempty recommendations per report, not candidates. Count reports without
any eligible nonblank content separately across all 100, and verify every
returned evidence slice. Use the same inputs and scoring rules for both
versions. Publish failures without changing the labels.

## Results

The labels and evaluator were frozen at [f0e4c39](https://github.com/SeriesWorks/radreport/commit/f0e4c39)
before changing the parser. Both versions used all 100 texts. The binary
scores below cover the same 96 labeled reports, including those with no
eligible sections. There were 11 positive and 85 negative labels.

| Version | TP | FP | FN | TN | Precision | Recall | F1 | Unscanned / 100 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| [0.9.0](results/format-090.json) | 7 | 6 | 4 | 79 | 53.8% | 63.6% | 58.3% | 9 |
| [0.9.1](results/format-091.json) | 10 | 4 | 1 | 81 | 71.4% | 90.9% | 80.0% | 1 |

Previously unscanned reports 1516, 1650 and 1652 now produced correct calls.
Report 1643 was scanned but the extractor missed an MRI/MRA order.
Report 1546 contained only technique and indication sections recognized by
the parser and was counted as a true negative despite being unscanned.
Of the four remaining false positives, two involve past recommendations
(1505, 1624), one a completed laboratory test (1610), and one CT acquisition
wording (1682). These are report-level judgments. No rules were tuned
on these misses.

The evaluator uses the same eligible-section proxy for both releases because
0.9.0 had no coverage flag. It checks for content beyond common delimiters.
The 0.9.1 flag requires alphabetic text and agreed on all 100 reports.
A positive scan flag does not guarantee every section was accessible.

## Reproduce

From a checkout containing these scripts, use Python 3.11 and the
[archive download instructions](MTSAMPLES.md#reproduce). The script verifies
the archive digest and checks for ID overlap. Run from the repository root
with no custom PYTHONPATH so each script imports the specified wheel.

```bash
set -eu
work=$(mktemp -d)
for version in 0.9.0 0.9.1; do
    python3 -m venv "$work/$version"
    py="$work/$version/bin/python"
    "$py" -m pip install "radreport==$version"
    "$py" benchmarks/format_holdout.py /tmp/mtsamples.zip > "$work/$version.json"
    diff -u "benchmarks/results/format-$(echo "$version" | tr -d .).json" "$work/$version.json"
done
```
