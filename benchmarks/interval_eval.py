"""Score one comparison per synthetic pair against a fixed 12 mm prior."""
import hashlib
import json
from collections import Counter
from pathlib import Path

import radreport

PRIOR = "Right renal cyst measures 12 mm."
DATA = Path(__file__).with_name("interval_pairs.jsonl")


def evaluate():
    raw = DATA.read_bytes()
    rows = [json.loads(line) for line in raw.splitlines()]
    if len({r["id"] for r in rows}) != len(rows):
        raise ValueError("Duplicate case ID")
    predicted, expected, correct = Counter(), Counter(), Counter()
    for r in rows:
        items = radreport.compare_reports(r["current"], PRIOR).comparisons
        r["actual"] = [[c.status, c.current_mm, c.prior_mm] for c in items]
        r["passed"] = r["actual"] == [[r["expected"], r["mm"], 12.0]]
        expected[r["expected"]] += 1
        predicted.update(c.status for c in items)
        if len(items) == 1 and items[0].status == r["expected"]:
            correct[r["expected"]] += 1
    metrics = {}
    for key in sorted(predicted.keys() | expected.keys()):
        tp = correct[key]
        metrics[key] = dict(tp=tp, fp=predicted[key]-tp, fn=expected[key]-tp,
                            precision=tp/predicted[key] if predicted[key] else None,
                            recall=tp/expected[key] if expected[key] else None)
    return dict(version=radreport.__version__, prior=PRIOR,
                sha256=hashlib.sha256(raw).hexdigest(),
                exact=sum(r["passed"] for r in rows), total=len(rows),
                metrics=metrics, cases=rows)


if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2))
