# Interval Change (Prior Comparison)

`ReportComparator` pairs measurable findings from a current and a prior report
for review. It labels pairs as **increased**, **decreased**, or **stable**, and
labels unmatched text as **new** or **resolved**.

```python
from radreport import compare_reports

result = compare_reports(current_text, prior_text, modality="CT")

result.has_progression        # True if anything is new or increased
result.status_counts()        # {"increased": 1, "new": 1, "stable": 1, ...}

for c in result.comparisons:
    if c.status in ("increased", "decreased"):
        print(c.anatomy, c.prior_mm, "→", c.current_mm, f"({c.percent_change:+.0f}%)")
    else:
        print(c.anatomy, c.status)
```

From parsed reports:

```python
from radreport import ReportParser, ReportComparator

p = ReportParser()
result = ReportComparator().compare(p.parse(cur, "CT"), p.parse(pri, "CT"))
```

## How matching works

- **Study measurements.** In "5 mm, previously 10 mm", comparison uses 5 mm.
  Both mentions remain available in the parsed report. Common historical cues
  are recognized in either study. Review complex timelines manually.
- **Persistence without a size.** After measured pairs are matched, a phrase
  like "left lung nodule unchanged" can match a single remaining measured
  prior. The status is `unmeasured`. Current size, delta and percent change are
  null. This status does not trigger `has_progression`. Other qualitative
  descriptions and ambiguous matches can still be missed.
- **Pairing.** Findings are paired across studies by anatomy and token overlap.
  Each pair must avoid a conflict between explicit `left` and `right` mentions.
  Leftover current findings are labeled `new` and leftover prior findings are
  labeled `resolved`. Review the source text to confirm either label.
- **Thresholds.** A change is called `increased`/`decreased` only when it clears
  **both** an absolute (default 2 mm) and a relative (default 20%) bar —
  suppressing measurement jitter. Everything else is `stable`.

## Tuning

```python
ReportComparator(min_abs_mm=3.0, min_pct=30.0, min_match_score=0.15)
```

Every `FindingComparison` is auditable: it records `prior_text`, `current_text`,
`prior_mm`, `current_mm`, `delta_mm`, `percent_change`, and the `match_score` it
was derived from.

## CLI

```bash
radreport current.txt --compare prior.txt --modality CT
```

> Decision support only. Thresholds are generic (loosely RECIST/Fleischner-
> inspired), not a certified society guideline, and matching is text-based — see
> [Known Issues](Known-Issues).
