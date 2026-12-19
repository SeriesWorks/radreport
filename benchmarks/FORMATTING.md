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
