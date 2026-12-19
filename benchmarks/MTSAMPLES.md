# External follow-up detection on MTSamples

## Protocol fixed before scoring

Does the full transcription explicitly propose at least one future imaging
exam? This is a binary report screen. It does not evaluate every action,
interval, modality, clinical appropriateness, or the 0.9.0 interval comparator.

Use the [public transcription mirror](https://huggingface.co/datasets/tchebonenko/MedicalTranscriptions/tree/24ab874d4834cc2559ad5f4bf9de51bbcd937d46).
Keep every nonempty Radiology transcription up to 2,000 characters after
trimming whitespace. Keep only the first exact duplicate. The length cap
limits review effort and biases the sample toward shorter notes. Preserve
punctuation and internal formatting. Use no title, description, specialty
metadata or inferred modality as model input. This collection includes
sample dictations and procedure notes. It is outside the documented
development sources but its provenance cannot exclude all possible overlap.

One AI reviewer screened action wording, surrounding passages and selected
report endings before running any predictor on this collection. This was
cue-assisted screening, not exhaustive clinical annotation. Missed wording
could bias negatives. No radiologist has adjudicated the labels. The reviewer
had prior knowledge of the library. The data source is external, the review
is not independent clinical validation.

[Reference labels](mtsamples_labels.csv) use the source index and zero-based,
end-exclusive character offsets for one supporting passage on each positive
or uncertain row. No transcription text is redistributed.

- Yes includes requested imaging, conditional suggestions, additional views,
  screening, and ultrasound or echocardiography. One instruction suffices.
- No includes indications for the current exam, missed historical appointments,
  completed studies, non-imaging care and clinical correlation alone.
- Unclear covers follow-up without explicit imaging (1491, 1497, 1697, 1705,
  1708) and an already scheduled study without an explicit new recommendation
  (1646). Exclude all six from the primary result. Also score them all as
  positive and all as negative in separate sensitivity analyses.

Compare fixed RadReport 0.9.0 (nonempty recommendations only), the same
detector including review candidates, a case-insensitive whole-word
`follow[- ]?up` search, and TF-IDF logistic regression. Train the latter only
on the 232 existing Open-i labeled reports, using all source sections,
lowercase word unigrams and bigrams, default TF-IDF, L2 regularization,
C=1, max_iter=1000, and the default 0.5 decision boundary. No tuning.
Report TP, FP, FN, TN, precision, recall and F1, plus errors by source ID.
Fail the run on missing data or extraction errors. Keep library rules fixed.

## Results (run after the labels above were committed)

The protocol section above is unchanged since the labels were frozen in
commit `4453383`. Everything below was added afterwards. Library rules were
not modified: `radreport/` is identical to the 0.9.0 release (`160dfcb`).

173 reports: 20 yes, 147 no, 6 unclear. Primary analysis excludes unclear
(167 reports). Full per-ID output: [`results/mtsamples-090.json`](results/mtsamples-090.json).

| Method | TP | FP | FN | TN | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|---:|---:|
| RadReport 0.9.0 | 14 | 0 | 6 | 147 | 1.000 | 0.700 | 0.824 |
| RadReport incl. review candidates | 14 | 1 | 6 | 146 | 0.933 | 0.700 | 0.800 |
| `follow[- ]?up` keyword | 5 | 5 | 15 | 142 | 0.500 | 0.250 | 0.333 |
| TF-IDF logistic regression (Open-i) | 20 | 135 | 0 | 12 | 0.129 | 1.000 | 0.229 |

Post-hoc 95% Wilson intervals for RadReport: precision 0.785–1.000,
recall 0.481–0.855. With 20 positives the recall estimate is imprecise.

Sensitivity analyses for the six unclear reports:

| Method | Unclear as positive (F1) | Unclear as negative (F1) |
|---|---:|---:|
| RadReport 0.9.0 | 0.791 (P 1.000, R 0.654) | 0.757 (P 0.824, R 0.700) |
| RadReport incl. candidates | 0.773 | 0.737 |
| Keyword | 0.488 | 0.286 |
| Logistic regression | 0.278 | 0.221 |

RadReport called three of the six unclear reports (1497, 1697, 1708). All
three say "follow-up" for an imaging finding without naming a modality.

### Baselines

The keyword search misses most positives because MTSamples recommendations
usually name the study ("consider CT", "further evaluation with MRI") and do
not use the word follow-up. Its five false positives are follow-up mentions
that do not propose imaging.

The logistic model was trained, as specified, only on 232 Open-i chest X-ray
reports in which about half are positive. Applied without tuning to longer,
multi-specialty notes it calls 161 of 173 reports positive. This shows the
domain shift a small supervised model faces. It is not evidence about
learned methods trained on in-domain data. No published, maintained
rule-based follow-up detector was compared in this round.

### Failure analysis

All six missed positives fall into two groups.

**Headings flattened into commas (4 misses: 1489, 1506, 1681, 1704).** In the
source CSV some headings appear as
`,IMPRESSION:,` inside a single line. The 0.9.0 parser only recognises a
heading at a line start or after sentence punctuation. When the transcription
begins with a heading such as `HISTORY:` or `TECHNIQUE:`, the whole report is
filed under that section. The extractor reads only impression,
recommendation, findings, preamble and addendum text, so nothing in those
reports is scanned.

Reproduced by `python benchmarks/mtsamples.py ARCHIVE --coverage benchmarks/results/mtsamples-090.json`
(output: [`results/mtsamples-090-coverage.json`](results/mtsamples-090-coverage.json)):

| Group | Reports | Yes | No | Unclear | TP | FN | FP |
|---|---:|---:|---:|---:|---:|---:|---:|
| Report text scanned | 134 | 16 | 114 | 4 | 14 | 2 | 0 |
| No text scanned | 39 | 4 | 33 | 2 | 0 | 4 | 0 |

Every report in this cohort parsed into a single section. Where text was
scanned, recall was 14/16 (0.875; 95% CI 0.640–0.965). The 33 unscanned negatives
count as true negatives despite the extractor never examining their text.
Precision describes only the 14 positive calls. It does not measure coverage.

**Wording not recognised (2 misses: 1707, 1739).** One phrases the study as
something the finding "can be correlated with" if necessary. The other
appends a duplex follow-up to a medication plan in a procedure note. The
0.9.0 rules treat correlation phrasing as comparison and do not read a
trailing "with a … follow-up" as a proposal.

**False positive with review candidates (1660).** A mammography note leaves
further assessment of a palpable abnormality to clinical judgement. It is
surfaced as a review candidate, not a recommendation, as intended.

### What this does and does not show

- All 14 flagged reports had a positive reference label. This report-level
  measure cannot verify individual actions or extracted details. Four of
  six missed reports had no eligible sections. Restoring headings alone
  may leave some instructions undetected.
- Labels come from one AI reviewer, cue-assisted, without radiologist
  adjudication. Missed wording could hide additional positives among the 147
  negatives, which would lower recall further.
- Per the protocol, no rules were changed in response to these failures. A
  future fix for flattened headings must be evaluated on a new frozen set,
  not on this one.

## Reproduce

```bash
curl --fail --location --output /tmp/mtsamples.zip \
  https://huggingface.co/datasets/tchebonenko/MedicalTranscriptions/resolve/24ab874d4834cc2559ad5f4bf9de51bbcd937d46/mtsamples.csv.zip
curl --fail --location --output /tmp/indiana_reports.csv \
  https://huggingface.co/datasets/sasi2004/chest-xrays-indiana-university/resolve/8d5c73f427234b77fa6d9c4bb2aa162ee08bbc29/indiana_reports.csv
# From this checkout, in a fresh Python 3.11 virtual environment
python -m pip install radreport==0.9.0 scikit-learn==1.6.1 numpy==1.26.4 scipy==1.15.3 joblib==1.5.1 threadpoolctl==3.6.0
python benchmarks/mtsamples.py /tmp/mtsamples.zip /tmp/indiana_reports.csv > results.json
python benchmarks/mtsamples.py /tmp/mtsamples.zip --coverage results.json
```

The script checks SHA-256 digests of both inputs and of the label file, and
fails on any mismatch. Results were produced with scikit-learn 1.6.1;
repeated runs gave byte-identical output. The RadReport and keyword arms
were re-run independently for this write-up and matched exactly.
