# radreport

Turn English-language radiology report text into structured data with Python or
from the command line. Radreport runs locally and has no runtime dependencies.

[![PyPI](https://img.shields.io/pypi/v/radreport)](https://pypi.org/project/radreport/)
[![Python](https://img.shields.io/badge/python-3.9+-blue.svg)](https://www.python.org/)
[![License](https://img.shields.io/badge/license-MIT-yellow.svg)](https://github.com/SeriesWorks/radreport/blob/main/LICENSE)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.21147297.svg)](https://doi.org/10.5281/zenodo.21147297)

## Install

```bash
python -m pip install radreport
```

The examples here reflect the source checkout. To use the latest changes, run
`python -m pip install .` from the repository root.

## Try it with a synthetic report

```python
from radreport import RecommendationExtractor, ReportParser

text = """FINDINGS:
A right upper lobe nodule measures 8 x 6 mm.
IMPRESSION:
Follow-up CT in 6 months is recommended.
"""

report = ReportParser().parse(text, modality="CT")
RecommendationExtractor().extract(report)

print(report.all_measurements[0].dimensions_mm)  # [8.0, 6.0]
print(report.recommendations[0].interval)         # 6 months
```

Use `report.to_json()` for the structured report or `report.to_flat_dict()` for
one row in a research dataset.

## Review every follow-up instruction

```bash
radreport reports/*.txt --format followup-csv -o followups.csv
```

Use this format to keep separate rows for CT in two months and MRI in three
months from the same report. The existing CSV format summarizes one report per
row. Filter `kind` for `recommendation` or uncertain `candidate`. Inputs with
no matches after scanning get `none_extracted`. Check `unscanned` rows separately.
They contain no eligible text and carry the review reason `no_eligible_text`.
Unreadable or empty reports get `failed` and
the command exits with status 1 after writing the other results. Use the
one-based input index to distinguish identical filenames. Review reasons and
modality options use a vertical bar separator.

Python recommendations and candidates expose `section`, `start` and `end`.
For parser-produced results, `report.raw_text[item.start:item.end]` returns
the matched clause. CSV uses the same zero-based, end-exclusive character
positions in the parsed text (UTF-8 BOM removed, file line endings normalized
to LF, after any requested redaction). Duplicates are collapsed. Inspect the
surrounding sentence for shared conditions. A missed extraction is possible.
Keep filenames and reports private or use `--deidentify` for generic labels.

## Command line

```bash
radreport report.txt --recommend
radreport - --recommend < report.txt
radreport reports/*.txt --deidentify --recommend --format csv -o cohort.csv
radreport current.txt --compare prior.txt --modality CT
radreport report.txt --template ct_chest
radreport --list-templates
radreport report.txt --fhir --modality CT
```

Batch JSON is an array whenever multiple inputs are supplied. If some inputs
fail, the command still writes successful results, prints diagnostics to stderr,
and exits with status `1`. See the [CLI reference](https://github.com/SeriesWorks/radreport/blob/main/wiki/CLI-Reference.md) for flags
and output formats.

## Guides

| Task | Guide |
|------|-------|
| Extract sections, anatomy, and measurements | [Parsing](https://github.com/SeriesWorks/radreport/blob/main/wiki/Parsing.md) |
| Pull out follow-up intervals and modalities | [Follow-up recommendations](https://github.com/SeriesWorks/radreport/blob/main/wiki/Follow-up-Recommendations.md) |
| Surface mentions of critical findings for review | [Critical findings](https://github.com/SeriesWorks/radreport/blob/main/wiki/Critical-Findings.md) |
| Compare measured findings across studies | [Prior-study comparison](https://github.com/SeriesWorks/radreport/blob/main/wiki/Interval-Change.md) |
| Check report wording against a checklist | [Templates](https://github.com/SeriesWorks/radreport/blob/main/wiki/Report-Templates.md) |
| Redact common identifiers before processing | [De-identification](https://github.com/SeriesWorks/radreport/blob/main/wiki/De-identification.md) |
| Export a FHIR DiagnosticReport | [FHIR export](https://github.com/SeriesWorks/radreport/blob/main/wiki/FHIR-Export.md) |

See the [Python API reference](https://github.com/SeriesWorks/radreport/blob/main/wiki/API-Reference.md) and the runnable
[synthetic end-to-end example](https://github.com/SeriesWorks/radreport/blob/main/examples/full_pipeline.py).

The [research workflow notebook](https://github.com/SeriesWorks/radreport/blob/main/examples/research_workflow.ipynb)
follows a small synthetic study from de-identification and batch parsing
through follow-up extraction with source offsets, prior comparison, template
checks, CSV and FHIR export, and the limitations to report. Run it with RadReport 0.9.1 and Jupyter.
The pandas dependency is optional.

On a [separate set of 100 longer transcriptions](https://github.com/SeriesWorks/radreport/blob/main/benchmarks/FORMATTING.md),
0.9.1 reduced unscanned reports from nine to one. It detected 10 of 11
labeled positives with four false positives. Four uncertain reports were
excluded from scoring. The provisional labels were assigned by an AI reviewer.

The [external MTSamples benchmark](https://github.com/SeriesWorks/radreport/blob/main/benchmarks/MTSAMPLES.md)
found that 0.9.0 flagged 14 of 20 reports with an explicit imaging recommendation
and none of 147 labeled negatives. Six ambiguous reports were scored separately.
In four of the six misses, the follow-up extractor scanned no text. Labels
were AI-assigned without radiologist review.

The [follow-up benchmarks](https://github.com/SeriesWorks/radreport/blob/main/benchmarks/README.md) cover chest X-rays and multiple
other report types and include a protocol for measuring reviewer time.

The [0.9.0 reliability evaluation](https://github.com/SeriesWorks/radreport/blob/main/benchmarks/RELIABILITY.md)
compares 32 synthetic report pairs. Exact matches rose from 16/32 on 0.8.1
to 30/32 on the first revised run and 32/32 after two targeted fixes.
The published cases and outputs show where the rules failed. This small
development set cannot estimate clinical accuracy.

## Use and limitations

Radreport accepts plain text. Rules and terminology are tuned for English, and
outputs are intended for research, integration work, and human review. Template
coverage measures textual mentions. Comparison labels reflect heuristic matching
between reports.

Review redacted text before sharing it. CLI de-identification also substitutes
numbered labels for input filenames. The Python redaction audit contains the
original matched text, and a FHIR `--patient-id` is copied into the output when
provided. See [known limitations](https://github.com/SeriesWorks/radreport/blob/main/KNOWN_ISSUES.md) for details by feature.

## Contributing

See [CONTRIBUTING.md](https://github.com/SeriesWorks/radreport/blob/main/CONTRIBUTING.md) for local setup and how to report a parsing
issue with a synthetic example. Changes are documented in the
[changelog](https://github.com/SeriesWorks/radreport/blob/main/CHANGELOG.md). If you use Radreport in research, see
[CITATION.cff](https://github.com/SeriesWorks/radreport/blob/main/CITATION.cff). The code is available under the [MIT license](https://github.com/SeriesWorks/radreport/blob/main/LICENSE).
