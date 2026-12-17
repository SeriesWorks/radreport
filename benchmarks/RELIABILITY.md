# RadReport 0.9.0 reliability evaluation

The question was whether the comparator uses the size reported for the current
study and avoids calling a persistent finding resolved when no new size is given.

## Results on 32 synthetic pairs

| Code snapshot | Exact matches | Cases missed | Full output |
|---|---:|---:|---|
| 0.8.1 (90bdd9e) | 16/32 | 16 | [Baseline](results/interval-081.json) |
| Original candidate (120ae1a) | 16/32 | 16 | [Candidate](results/interval-candidate.json) |
| First revision (34a8a9b) | 30/32 | 2 | [First run](results/interval-first.json) |
| After reviewing the misses (ab22c70) | 32/32 | 0 | [Retest](results/interval-retest.json) |

The original candidate improved some comparisons but lost others when an
addendum turned the preceding report body into a preamble. Case 08 shows this
regression. The first revision kept the body as findings, recognized more
historical measurements, and limited persistence matching to a clause.

On the first revised run, case 20 interpreted “again seen” as an unmatched
prior. Case 25 incorrectly paired a liver cyst with a prior renal cyst. We
then changed the rules to recognize the phrase and reject conflicting organ
sites. **The 32/32 retest includes those two development cases.**

### Status precision and recall

Each cell gives precision / recall, rounded to one decimal percent. A dash
means the denominator is zero. The JSON outputs include counts and raw values.

| Status | Expected | 0.8.1 | First revision | Retest |
|---|---:|---:|---:|---:|
| decreased | 10 | 50.0 / 10.0 | 100 / 100 | 100 / 100 |
| increased | 4 | 100 / 100 | 100 / 100 | 100 / 100 |
| stable | 5 | 38.5 / 100 | 100 / 100 | 100 / 100 |
| resolved | 6 | 46.2 / 100 | 83.3 / 83.3 | 100 / 100 |
| unmeasured | 7 | — / 0 | 85.7 / 85.7 | 100 / 100 |
| new | 0 | 0 / — | — / — | — / — |

[Inputs and expected labels](interval_pairs.jsonl) and the [scorer](interval_eval.py)
were frozen at c82bc05 before revising the rules. All pairs use the same prior,
“Right renal cyst measures 12 mm.” Each requires one comparison with the expected
status, current size (possibly null), and prior size of 12 mm. For status metrics,
only a single prediction with the expected label earns a true positive. Extra
predictions count as false positives and a missed expected result as a false
negative. Precision is TP/(TP+FP) and recall is TP/(TP+FN).

The labels were authored for development, without independent adjudication.
They reflect known problem patterns. Seven cases require the new unmeasured
status, which 0.8.1 could not emit. The set has no positive examples of new
findings and cannot assess general lesion matching, multiple timelines, or
clinical performance. A resolved label can still mean a failed text match.
Review source reports before interpreting changes.

## Separate checks

- The [original audit](radreport_audit.py) went from [67/73](results/audit-081.json)
  to [73/73](results/audit-090.json). Six improvements cover addendum separation,
  two comparisons, and three FHIR checks. These heterogeneous regression checks
  include development examples. They do not validate an entire FHIR profile.
- We reran [follow-up extraction](README.md) using the pinned Open-i CSV and
  three existing labeled samples. Both versions detected 119 positives with
  0 false positives, 0 false negatives and 113 true negatives (precision and
  recall both 100%). Counting review candidates as positives adds three false
  positives. These provisional labels informed development. This checks
  follow-up detection only. The 232 reports do not validate interval comparisons.

## Reproduce offline from a Git checkout

Run from the repository root with Python 3.11. The two scorers use the same
current scripts and inputs for every archived package. No installation or
network access is needed in a checkout with the listed commits.

```bash
set -eu
work=$(mktemp -d)
for pair in 90bdd9e:081 120ae1a:candidate 34a8a9b:first ab22c70:retest; do
    ref=${pair%:*}
    label=${pair#*:}
    mkdir "$work/$label"
    git archive "$ref" radreport | tar -x -C "$work/$label"
    PYTHONPATH="$work/$label" python3 benchmarks/interval_eval.py > "$work/$label.json"
    diff -u "benchmarks/results/interval-$label.json" "$work/$label.json"
done
for pair in 081:081 retest:090; do
    PYTHONPATH="$work/${pair%:*}" python3 benchmarks/radreport_audit.py > "$work/audit-${pair#*:}.json"
    diff -u "benchmarks/results/audit-${pair#*:}.json" "$work/audit-${pair#*:}.json"
done
```

For the separate Open-i check, download and verify the CSV using the
[follow-up instructions](README.md). In the same shell, run the following.
Processing time varies by machine.

```bash
for label in 081 retest; do
    PYTHONPATH="$work/$label" python3 benchmarks/followup.py --openi /tmp/indiana_reports.csv
done
```
