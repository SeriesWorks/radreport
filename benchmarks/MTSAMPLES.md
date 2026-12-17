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
