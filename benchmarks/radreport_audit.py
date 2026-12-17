"""Read-only RadReport challenge set. Python 3.9+.
Run with python radreport_audit.py. Optionally add --negex Annotations-1-120.txt
or --speed benchmarks/synthetic_followup.json. Only synthetic cases are printed.
Compare the same script in environments with radreport==0.8.1 and ==0.9.0.
Checks are expectations for review, not estimates of clinical accuracy.
"""
import argparse
import base64
import collections
import csv
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import statistics
import time

import radreport as rr
from radreport.critical_findings import CRITICAL_TERMS, _is_negated

parse = rr.ReportParser().parse
extract = rr.RecommendationExtractor().extract
checks = []


def check(group, case, expected, actual):
    checks.append(dict(group=group, case=case, expected=expected, actual=actual,
                       passed=actual == expected))


def challenge():
    for a, b in [('CT', 'MRI'), ('MRI', 'CT'), ('CT', 'US'), ('MRI', 'US')]:
        for phrase, expected in [
            (f'No {a} follow-up is indicated and {b} in 6 months is recommended.', [b]),
            (f'Recommend {a} in 6 months and {b} in 3 months is not required.', [a]),
            (f'Do not obtain {a} in 3 months and {b} in 6 months.', []),
            (f'Obtain {a} in 3 months and {b} in 6 months.', [a, b]),
            (f'No {a} follow-up is indicated. {b} in 6 months is recommended.', [b]),
        ]:
            items = extract(parse(phrase)).recommendations
            check('scope', phrase, expected, [i.modality for i in items])
    for phrase in ['Recommend against follow-up CT in 3 months.',
                   'Follow-up CT in 3 months has been cancelled.',
                   'Repeat CT in 3 months is no longer recommended.',
                   'CT in 3 months was recommended but is no longer needed.']:
        items = extract(parse(phrase)).recommendations
        check('withdrawn or negative', phrase, [], [i.modality for i in items if not i.review_reasons])
    phrase = 'If symptoms persist, obtain CT in 3 months and repeat MRI in 6 months.'
    check('condition', phrase, [True, True], ['conditional' in i.review_reasons
          for i in extract(parse(phrase)).recommendations])
    if hasattr(rr.FollowUpRecommendation, 'start'):
        s = 'Findings: café.\r\nImpression: Recommend against MRI in 3 months. MRI in 3 months.'
        check('location', s, [[s.rindex('MRI'), len(s)]],
              [[i.start, i.end] for i in extract(parse(s)).recommendations])
    for name in ['Jane Smith', 'Alex Green', 'Alan Brown', 'Jane Example']:
        for title in ['Dr.', 'Mr.', 'Ms.']:
            s = title + ' ' + name
            check('full titled name', s, '[NAME]', rr.Deidentifier().deidentify(s).text)
        s = 'Patient Name: ' + name
        check('header name', s, 'Patient Name: [NAME]', rr.Deidentifier().deidentify(s).text)
    for s, token in [('MRN: AB1234567', 'AB1234567'), ('MRN: 12345678', '12345678'),
                     ('Accession No. 12345678', '12345678'), ('DOB: 1980/01/01', '1980/01/01'),
                     ('Phone: (202)555-0100', '555-0100'), ('Phone: (202) 555-0100', '555-0100'),
                     ('MRN: 12345678    Name: Jane Example', 'Jane Example')]:
        check('identifier removed', s, True, token not in rr.Deidentifier().deidentify(s).text)
    for s, expected in [('No change in small pneumothorax.', False),
                        ('Pneumothorax is not seen.', True),
                        ('No effusion, but a small pneumothorax is present.', False),
                        ('No pneumothorax.', True), ('Pneumothorax present.', False)]:
        r = rr.CriticalFindingsDetector().detect(parse(s))
        check('negated', s, [expected], [i.negated for i in r.critical_findings if i.term == 'pneumothorax'])
    for s, expected in [('Mass measures 1.2 × 0.8 cm.', [[12.0, 8.0]]),
                        ('Nodule is 8 mm.', [[8.0]]), ('Length 2 in.', [[50.8]]),
                        ('There are 2 in the right lung.', []),
                        ('Left nodule 5 mm. Right nodule 5 mm.', [[5.0], [5.0]])]:
        check('measurement mentions', s, expected, [m.dimensions_mm for m in parse(s).all_measurements])
    for s, expected in [('Findings: A. Impression: B.', ['findings', 'impression']),
                        ('FINDINGS\nA\nIMPRESSION\nB', ['findings', 'impression']),
                        ('Clear.', ['findings']),
                        ('Impression: A.\nAddendum: B.', ['impression', 'addendum'])]:
        check('section', s, expected, [x.name for x in parse(s).sections])
    prior = parse('Left lung nodule measures 10 mm.')
    for s, expected in [('Left lung nodule measures 5 mm.', ['decreased']),
                        ('Left lung nodule measures 5 mm, previously 10 mm.', ['decreased']),
                        ('Left lung nodule measures 1 cm.', ['stable'])]:
        check('comparison', s, expected, [x.status for x in rr.ReportComparator().compare(parse(s), prior).comparisons])
    s = 'Left lung nodule unchanged.'
    check('comparison', s + ' Avoid resolved', False,
          any(x.status == 'resolved' for x in rr.ReportComparator().compare(parse(s), prior).comparisons))
    for s, expected in [('Indication: lung mass.\nFindings: Normal.', []),
                        ('Findings: No pneumothorax.', ['pleura'])]:
        match = rr.TemplateMatcher().match(parse(s), template='ct_chest')
        check('template', s, expected, [x.key for x in match.covered_items])
    export = rr.FHIRExporter().export
    s = 'Findings:\nImpression: Normal.'
    obj = export(parse(s))
    check('FHIR', 'attachment round trip', s, base64.b64decode(obj['presentedForm'][0]['data']).decode())
    check('FHIR', 'empty string in section extensions', False,
          any(x.get('valueString') == '' for ext in obj.get('extension', []) for x in ext.get('extension', [])))
    for kw, key, regex in [({'issued_dt': datetime(2026, 1, 1)}, 'issued', r'(Z|[+-]\d\d:\d\d)$'),
                           ({'report_id': 'bad id'}, 'id', r'^[A-Za-z0-9.-]{1,64}$')]:
        try:
            valid = bool(re.search(regex, export(parse('Normal.'), **kw)[key]))
        except ValueError:
            valid = True
        check('FHIR', 'reject or normalize invalid ' + key, True, valid)


def negex(path):
    # https://github.com/weissman-lab/negex/blob/main/Annotations-1-120.txt
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != 'db2fc5ddda586adb7daccf7d52a323a754b0ec3c35a87e67ee5ee38382722bd6':
        raise ValueError('NegEx input differs from the audit snapshot')
    counts = collections.defaultdict(collections.Counter)
    with path.open(encoding='utf-8', newline='') as f:
        rows = csv.reader(f, delimiter='\t')
        next(rows)
        for _, term, sentence, label in rows:
            term = term.lower().strip()
            expected = label == 'Negated'
            matches = list(re.finditer(r'(?<!\w)' + re.escape(term) + r'(?!\w)', sentence, re.I))
            if len(matches) == 1:
                actual = _is_negated(sentence, matches[0].start())
                counts['unique span'][f'gold_negated={expected}, predicted_negated={actual}'] += 1
            if term in CRITICAL_TERMS:
                report = rr.CriticalFindingsDetector().detect(parse(sentence))
                actual = next((i.negated for i in report.critical_findings if i.term == term), None)
                counts['vocabulary overlap'][f'gold_negated={expected}, predicted_negated={actual}'] += 1
    return counts


def speed(path):
    cases = json.loads(path.read_text(encoding='utf-8'))
    def run(n):
        start = time.perf_counter()
        for i in range(n):
            c = cases[i % len(cases)]
            extract(parse(c['text'], modality=c['modality'])).to_flat_dict(include_follow_up_review=True)
        return time.perf_counter() - start
    run(100)
    return 10000 / statistics.median(run(10000) for _ in range(3))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--negex', type=Path)
    parser.add_argument('--speed', type=Path)
    args = parser.parse_args()
    challenge()
    results = dict(version=rr.__version__, checks=checks)
    if args.negex:
        results['negex'] = negex(args.negex)
    if args.speed:
        results['reports_per_second'] = speed(args.speed)
    print(json.dumps(results, indent=2, ensure_ascii=False))
