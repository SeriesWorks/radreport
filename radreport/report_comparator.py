"""
Interval-change detector: compares a current radiology report against a prior
study and classifies each trackable finding as new / increased / decreased /
stable / resolved / unmeasured.

This answers the single most common question asked of a follow-up study:
*is the lesion growing?* Tumor-response assessment (RECIST-style) and nodule
surveillance (Fleischner-style) both hinge on the interval change of a measured
lesion's largest dimension — and that is exactly what this module extracts.

Like everything else in radreport it is rule-based, zero-dependency, and fully
auditable: matching between studies is a transparent anatomy + token-overlap
score, and every comparison records the texts and measurements it was derived
from. No ML, no embeddings, no external service.

Scope: the comparator tracks *measurable* findings — findings that carry an
extractable measurement (nodules, masses, lymph nodes, effusions with a size).
Explicit persistence without a size can qualify an unmatched prior finding
for review. Other qualitative statements are outside the comparison scope.

IMPORTANT: Interval-change classification is decision support for human review,
not a substitute for a radiologist directly comparing the images. Thresholds are
generic defaults, not a specific society guideline.
"""

import re
from dataclasses import replace
from typing import Optional

from .report_schema import ParsedReport, Finding, FindingComparison, ComparisonResult


# Default change thresholds for the largest dimension. A change is only called
# "increased"/"decreased" when it clears BOTH an absolute and a relative bar,
# which suppresses noise from measurement/rounding jitter on small lesions.
# These are deliberately generic (loosely RECIST/Fleischner-inspired), not a
# certified implementation of any one society guideline — override as needed.
DEFAULT_MIN_ABS_MM = 2.0     # absolute change in mm
DEFAULT_MIN_PCT = 20.0       # relative change in percent

# Minimum token-overlap score for two findings to be considered the same lesion.
DEFAULT_MIN_MATCH_SCORE = 0.18

# Tokens that carry no matching signal — measurements, units, and filler.
_STOPWORDS = {
    "the", "a", "an", "is", "are", "was", "were", "of", "in", "on", "at", "to",
    "and", "or", "with", "without", "there", "no", "seen", "noted", "measuring",
    "measures", "now", "previously", "prior", "which", "that", "this", "again",
    "mm", "cm", "in", "x", "by", "approximately", "approx", "about", "size",
    "sized", "left", "right",
}
_TOKEN_RE = re.compile(r"[a-z]+")
_LATERALITY = re.compile(r"\b(left|right)\b", re.IGNORECASE)


def _tokens(text: str) -> set[str]:
    """Content tokens of a finding sentence, minus stopwords and numerics."""
    return set(_TOKEN_RE.findall(text.lower())) - _STOPWORDS


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    inter = len(a & b)
    union = len(a | b)
    return inter / union if union else 0.0


_HISTORICAL_SIZE = re.compile(
    r"\b(?:previously|formerly|prior(?: exam| study)?|compared (?:to|with)|"
    r"(?:decreased|increased|down|up) from)"
    r"(?:\s+(?:measuring|measured|measures|was|of|size|at|approximately|about))*"
    r"[\s:~]*$", re.I,
)
_SECOND_SIZE = re.compile(r"\b(?:was|versus|vs\.?|from)\s*$", re.I)
_TRAILING_HISTORY = re.compile(
    r"\s+(?:previously|formerly|on (?:the )?(?:prior|previous)(?: study| exam| scan)?)\b", re.I
)
_PERSISTENCE = re.compile(r"\b(?:unchanged|stable|persists?|persistent|still present|again seen)\b", re.I)
_NO_CHANGE = re.compile(r"\b(?:no|without) (?:significant |interval )?change\b", re.I)
_NEGATIVE = re.compile(r"\b(?:no|not|without|resolved|absent)\b", re.I)


_SITE = re.compile(
    r"\b(?:renal|kidneys?|hepatic|liver|pulmonary|lungs?|adrenal|pancreatic|pancreas|"
    r"splenic|spleen|ovarian|ovary|thyroid|breast)\b", re.I,
)
_SITE_NAMES = {"renal": "kidney", "kidneys": "kidney", "hepatic": "liver",
               "pulmonary": "lung", "lungs": "lung", "pancreatic": "pancreas",
               "splenic": "spleen", "ovarian": "ovary"}


def _sites(text: str) -> set[str]:
    return {_SITE_NAMES.get(word, word) for word in _SITE.findall(text.lower())}


def _persistence_clause(text: str) -> Optional[str]:
    # A separate negative clause need not negate the persistence cue.
    for clause in re.split(r"[,;]|\band\b", text, flags=re.I):
        normalized = _NO_CHANGE.sub("unchanged", clause)
        if _PERSISTENCE.search(normalized) and not _NEGATIVE.search(normalized):
            return clause.strip()
    return None


def _study_measurements(finding: Finding) -> Finding:
    """Exclude quoted earlier sizes from comparison only, retaining the source."""
    offset = 0
    sizes = []
    for size in finding.measurements:
        start = finding.text.find(size.raw, offset)
        if start >= 0:
            prefix = finding.text[offset:start]
            offset = start + len(size.raw)
            # Only interpret ambiguous cues like "was" after a current size.
            if (_HISTORICAL_SIZE.search(prefix)
                    or (sizes and _SECOND_SIZE.search(prefix))
                    or _TRAILING_HISTORY.match(finding.text, offset)):
                continue
        if size.dimensions_mm:
            sizes.append(size)
    return replace(finding, measurements=sizes)


def _trackable_findings(report: ParsedReport, *, include_persistent: bool = False) -> list[Finding]:
    """
    Measured findings and optionally explicit persistence without a size.
    Deduplicated by text so a lesion repeated across sections is tracked once.
    """
    out: list[Finding] = []
    seen: set[str] = set()
    for section in report.sections:
        if section.name not in ("findings", "impression"):
            continue
        for f in section.findings:
            f = _study_measurements(f)
            if not f.measurements:
                if not include_persistent:
                    continue
                clause = _persistence_clause(f.text)
                if not clause:
                    continue
                # Match only the persistence clause, not a separate finding.
                f = replace(f, text=clause)
            key = f.text.strip().lower()
            if key in seen:
                continue
            seen.add(key)
            out.append(f)
    return out


def _largest_mm(finding: Finding) -> float:
    return max(m.largest_dimension_mm for m in finding.measurements if m.dimensions_mm)


def _match_score(current: Finding, prior: Finding) -> Optional[float]:
    """
    Score comparable findings in [0, 1]. Reject pairs with conflicting
    laterality when each finding explicitly names just one side.
    """
    current_sides = set(_LATERALITY.findall(current.text.lower()))
    prior_sides = set(_LATERALITY.findall(prior.text.lower()))
    if len(current_sides) == len(prior_sides) == 1 and current_sides != prior_sides:
        return None

    score = _jaccard(_tokens(current.text), _tokens(prior.text))
    if current.anatomy and prior.anatomy:
        if current.anatomy == prior.anatomy:
            score += 0.25
        else:
            score -= 0.15
    return max(0.0, min(1.0, score))


class ReportComparator:
    """
    Compares a current ParsedReport against a prior one and classifies the
    interval change of every measurable finding.

    Usage:
        comparator = ReportComparator()
        result = comparator.compare(current_report, prior_report)
        for c in result.comparisons:
            print(c.status, c.anatomy, c.prior_mm, "->", c.current_mm)

    Args (constructor):
        min_abs_mm:      absolute mm change required to leave "stable"
        min_pct:         relative % change required to leave "stable"
        min_match_score: token-overlap threshold to pair two findings
    """

    def __init__(
        self,
        min_abs_mm: float = DEFAULT_MIN_ABS_MM,
        min_pct: float = DEFAULT_MIN_PCT,
        min_match_score: float = DEFAULT_MIN_MATCH_SCORE,
    ):
        self.min_abs_mm = min_abs_mm
        self.min_pct = min_pct
        self.min_match_score = min_match_score

    def _classify_change(self, current_mm: float, prior_mm: float) -> str:
        delta = current_mm - prior_mm
        if delta == 0:
            return "stable"
        pct = (delta / prior_mm * 100.0) if prior_mm else 0.0
        if abs(delta) >= self.min_abs_mm and abs(pct) >= self.min_pct:
            return "increased" if delta > 0 else "decreased"
        return "stable"

    def compare(
        self, current: ParsedReport, prior: ParsedReport
    ) -> ComparisonResult:
        """
        Compare `current` against `prior`. Returns a ComparisonResult with one
        FindingComparison per trackable finding on either side.

        Matching is greedy and one-to-one: the highest-scoring current/prior
        pairs above `min_match_score` are locked in first; leftovers on the
        current side become "new" and prior leftovers "resolved" unless a unique
        persistence mention supports "unmeasured".
        """
        current_items = _trackable_findings(current, include_persistent=True)
        cur_findings = [f for f in current_items if f.measurements]
        qualitative = [f for f in current_items if not f.measurements]
        pri_findings = _trackable_findings(prior)

        # Score every cross pair, then greedily accept best matches first.
        candidates = []
        for ci, cf in enumerate(cur_findings):
            for pi, pf in enumerate(pri_findings):
                s = _match_score(cf, pf)
                if s is not None and s >= self.min_match_score:
                    candidates.append((s, ci, pi))
        candidates.sort(key=lambda t: t[0], reverse=True)

        matched_cur: dict[int, tuple[int, float]] = {}
        matched_pri: set[int] = set()
        for s, ci, pi in candidates:
            if ci in matched_cur or pi in matched_pri:
                continue
            matched_cur[ci] = (pi, s)
            matched_pri.add(pi)

        comparisons: list[FindingComparison] = []

        # Matched pairs → increased / decreased / stable
        for ci, (pi, score) in sorted(matched_cur.items()):
            cf, pf = cur_findings[ci], pri_findings[pi]
            cur_mm, pri_mm = _largest_mm(cf), _largest_mm(pf)
            delta = round(cur_mm - pri_mm, 2)
            pct = round((delta / pri_mm * 100.0), 1) if pri_mm else None
            comparisons.append(FindingComparison(
                status=self._classify_change(cur_mm, pri_mm),
                anatomy=cf.anatomy or pf.anatomy,
                current_text=cf.text,
                prior_text=pf.text,
                current_mm=cur_mm,
                prior_mm=pri_mm,
                delta_mm=delta,
                percent_change=pct,
                match_score=round(score, 3),
            ))

        # Unmatched current → new
        for ci, cf in enumerate(cur_findings):
            if ci in matched_cur:
                continue
            comparisons.append(FindingComparison(
                status="new",
                anatomy=cf.anatomy,
                current_text=cf.text,
                current_mm=_largest_mm(cf),
            ))

        # Only use a qualitative mention when it identifies a unique remaining
        # prior. Anatomy alone or a shared descriptor like "stable" is insufficient.
        for cf in qualitative:
            sites = _sites(cf.text)
            terms = _tokens(_SITE.sub("", _PERSISTENCE.sub("", cf.text)))
            if cf.anatomy:
                terms.discard(cf.anatomy)
            matches = []
            for pi, pf in enumerate(pri_findings):
                if pi in matched_pri or not terms.intersection(_tokens(pf.text)):
                    continue
                prior_sites = _sites(pf.text)
                if sites and prior_sites and sites.isdisjoint(prior_sites):
                    continue
                if not sites and cf.anatomy and pf.anatomy and cf.anatomy != pf.anatomy:
                    continue
                score = _match_score(cf, pf)
                if score is not None and score >= self.min_match_score:
                    matches.append((pi, score))
            if len(matches) == 1:
                pi, score = matches[0]
                pf = pri_findings[pi]
                matched_pri.add(pi)
                comparisons.append(FindingComparison(
                    status="unmeasured", anatomy=cf.anatomy or pf.anatomy,
                    current_text=cf.text, prior_text=pf.text,
                    prior_mm=_largest_mm(pf), match_score=round(score, 3),
                ))

        # Unmatched prior → resolved
        for pi, pf in enumerate(pri_findings):
            if pi in matched_pri:
                continue
            comparisons.append(FindingComparison(
                status="resolved",
                anatomy=pf.anatomy,
                prior_text=pf.text,
                prior_mm=_largest_mm(pf),
            ))

        # Order: worrying first (new, increased), then stable/decreased, resolved last
        status_order = {
            "increased": 0, "new": 1, "decreased": 2, "stable": 3, "unmeasured": 4, "resolved": 5,
        }
        comparisons.sort(key=lambda c: status_order.get(c.status, 9))
        return ComparisonResult(comparisons=comparisons)


def compare_reports(
    current_text: str,
    prior_text: str,
    modality: Optional[str] = None,
    **comparator_kwargs,
) -> ComparisonResult:
    """
    Convenience wrapper: parse two raw report strings and compare them.

        result = compare_reports(current_txt, prior_txt, modality="CT")

    Extra keyword arguments are forwarded to ReportComparator (e.g. min_pct=25).
    """
    from .report_parser import ReportParser

    parser = ReportParser()
    current = parser.parse(current_text, modality=modality)
    prior = parser.parse(prior_text, modality=modality)
    return ReportComparator(**comparator_kwargs).compare(current, prior)
