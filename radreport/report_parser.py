"""
Core radiology report parser.
Extracts structured data from free-text radiology reports.
"""

import re
from typing import Optional
from .report_schema import (
    ParsedReport, ReportSection, Measurement, Finding
)


# Common section headers across radiology report styles.
# A header must end at a colon or occupy its own line. A colon also identifies
# inline headers after punctuation or a flattened field separator. Match
# the separator rather than rewriting text, so source offsets stay valid.
SECTION_PATTERNS = {
    name: (
        rf"(?im)(?:(?:^\ufeff?|(?<=\r))[ \t]*(?:{aliases})[ \t]*(?::[ \t]*|(?=\r|$))"
        rf"|(?:(?<=[.!?])[ \t]+|[,;|][ \t]*)(?:{aliases})[ \t]*:[ \t]*)"
    )
    for name, aliases in {
        "indication": (
            r"indications?|clinic|history|reason[ \t]+for[ \t]+(?:exam(?:ination)?|study)|"
            r"(?:clinical|research)[ \t]+(?:indication|history|information|data|query|question)"
            r"(?:[ \t]*(?:[,/][ \t]*(?:indication|question|justification(?: for procedure)?)))*|"
            r"(?:clinical[ \t]*/[ \t]*indication)|question|requested[ \t]+exam(?:ination)?|exam[ \t]+request|"
            r"examination[ \t]+request"
        ),
        "technique": r"technique|procedure|protocol|method",
        "comparison": r"comparison|prior[ \t]+(?:study|exam)|previous",
        "findings": (
            r"findings?(?:[ \t]+and[ \t]+assessment)?|technique[ \t]+and[ \t]+findings|observations?|results?|"
            r"(?:the[ \t]+)?(?:ct|mri|ultrasound|radiograph)[ \t]+(?:\w+[ \t]+){0,8}(?:shows|demonstrates)"
        ),
        "impression": r"impressions?|conclusions?|summary|assessment|diagnosis",
        "addendum": r"addendum|addenda",
        "recommendation": r"recommendations?|follow[- ]?up|advised",
    }.items()
}

_NUMBER = r"(?:\d+(?:\.\d+)?|\.\d+)"
_DIMENSION_SEPARATOR = r"\s*[xX×]\s*"
_MEASUREMENT = re.compile(
    rf"(?<![\w.])(?P<dimensions>{_NUMBER}(?:{_DIMENSION_SEPARATOR}{_NUMBER}){{0,2}})"
    r"\s*(?P<unit>mm|cm|in)\b",
    re.IGNORECASE,
)

# A count followed by a location ("2 in the right lung") is not an
# inch measurement. Preserve standalone inch units.
_IN_LOCATION = re.compile(
    r"\s+(?:the|a|an|each|both|either|total|number|all|left|right|segment|"
    r"series|image|view|this|that|these|those)\b", re.IGNORECASE,
)

# Anatomy subsection keywords for finding-level parsing
ANATOMY_KEYWORDS = [
    "lung", "lungs", "heart", "cardiac", "mediastinum", "pleura", "pleural",
    "liver", "spleen", "kidney", "kidneys", "pancreas", "adrenal", "gallbladder",
    "bowel", "colon", "appendix", "bladder", "uterus", "ovary", "prostate",
    "aorta", "vascular", "lymph", "lymphadenopathy",
    "brain", "cerebral", "ventricle", "sulci", "white matter", "posterior fossa",
    "spine", "vertebra", "disc", "cord", "canal",
    "bone", "osseous", "fracture", "joint",
    "soft tissue", "chest wall", "abdomen", "pelvis",
]


def _normalize_measurement(value: float, unit: str) -> float:
    """Normalize all measurements to millimeters."""
    unit = unit.lower()
    if unit == "cm":
        return round(value * 10, 2)
    if unit == "in":
        return round(value * 25.4, 2)
    return round(value, 2)


def _extract_measurements(text: str) -> list[Measurement]:
    """Extract and normalize all measurements from a text block."""
    measurements = []

    for match in _MEASUREMENT.finditer(text):
        raw = match.group()
        unit = match["unit"].lower()
        if unit == "in" and _IN_LOCATION.match(text, match.end()):
            continue
        # Each regex match represents a separate source mention, even if
        # two distinct lesions have exactly the same dimensions.
        dimensions = re.split(_DIMENSION_SEPARATOR, match["dimensions"])
        measurements.append(Measurement(
            raw=raw,
            dimensions_mm=[_normalize_measurement(float(value), unit) for value in dimensions],
            unit_original=unit,
        ))

    return measurements


def _section_ranges(text: str) -> dict[str, list[tuple[int, int]]]:
    """
    Split report text into labeled sections.
    Keep each original half-open range, including repeated sections.
    """
    # Find all section header positions
    hits = []
    for section_name, pattern in SECTION_PATTERNS.items():
        for match in re.finditer(pattern, text):
            hits.append((match.start(), match.end(), section_name))

    if not hits:
        # No sections detected — treat the whole thing as findings
        return {"findings": [(0, len(text))]}

    # Adjacent delimiters may surround an empty section. Never consume
    # the next header's separator as part of the current content.
    hits.sort()

    sections = {}
    for i, (_, end, name) in enumerate(hits):
        next_start = hits[i + 1][0] if i + 1 < len(hits) else len(text)
        while end < next_start and text[end] in " \t,;|":
            end += 1
        sections.setdefault(name, []).append((end, next_start))

    # Capture any text before the first section header as preamble
    if hits[0][0] > 0:
        preamble = text[:hits[0][0]].strip("\ufeff \r\n\t,;|")
        if preamble:
            # Adding only an addendum should not demote an otherwise
            # unsectioned report from findings to preamble.
            if set(sections) == {"addendum"}:
                sections = {"findings": [(0, hits[0][0])], **sections}
            else:
                sections["preamble"] = [(0, hits[0][0])]

    return sections


def _extract_findings_from_section(text: str) -> list[Finding]:
    """
    Parse individual findings from a findings section.
    Groups sentences by anatomy keyword when possible.
    """
    findings = []
    sentences = re.split(r'(?i)(?<!\bvs\.)(?<=[.!?])\s+|\n', text)

    for sentence in sentences:
        sentence = sentence.strip()
        if not sentence:
            continue

        anatomy = None
        lower = sentence.lower()
        for kw in ANATOMY_KEYWORDS:
            if kw in lower:
                anatomy = kw
                break

        measurements = _extract_measurements(sentence)

        findings.append(Finding(
            text=sentence,
            anatomy=anatomy,
            measurements=measurements,
        ))

    return findings


class ReportParser:
    """
    Main parser class for radiology free-text reports.

    Usage:
        parser = ReportParser()
        result = parser.parse(report_text)
    """

    def parse_batch(
        self,
        texts: list,
        modality: Optional[str] = None,
    ) -> list:
        """
        Parse a list of report texts.

        Args:
            texts:    List of raw report strings.
            modality: Modality hint applied to all reports (e.g. "CT").

        Returns:
            List of ParsedReport objects, one per input.
            Entries that fail (empty text, etc.) are returned as None.
        """
        results = []
        for text in texts:
            try:
                results.append(self.parse(text, modality=modality))
            except ValueError:
                results.append(None)
        return results

    def parse(self, text: str, modality: Optional[str] = None) -> ParsedReport:
        """
        Parse a free-text radiology report into structured data.

        Args:
            text:     Raw report text (plain text or lightly formatted).
            modality: Optional hint — "CT", "MRI", "XR", "US", "NM", etc.

        Returns:
            ParsedReport dataclass with sections, findings, measurements.
        """
        if not text or not text.strip():
            raise ValueError("Report text cannot be empty.")

        ranges = _section_ranges(text)
        raw_sections = {
            name: "\n".join(text[start:end].strip() for start, end in parts)
            for name, parts in ranges.items()
        }

        sections: list[ReportSection] = []
        all_measurements: list[Measurement] = []

        for name, content in raw_sections.items():
            measurements = _extract_measurements(content)
            all_measurements.extend(measurements)

            findings = []
            if name in ("findings", "impression"):
                findings = _extract_findings_from_section(content)

            sections.append(ReportSection(
                name=name,
                raw_text=content,
                source_ranges=ranges[name],
                findings=findings,
                measurements=measurements,
            ))

        # Pull out impression text for convenience
        impression_text = raw_sections.get("impression", "")
        findings_text = raw_sections.get("findings", "")

        return ParsedReport(
            raw_text=text,
            modality=modality,
            sections=sections,
            impression=impression_text,
            findings_text=findings_text,
            all_measurements=all_measurements,
        )
