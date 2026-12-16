from radreport import ReportParser, RecommendationExtractor


def extract(text):
    return RecommendationExtractor().extract(ReportParser().parse(text))


def test_source_ranges_preserve_unicode_repeated_headers_and_legacy_export():
    phrase = "Obtain CT in two months and MRI in three months."
    text = f"History: {phrase}\r\nFindings: café.\r\nImpression: Clear.\r\nImpression: {phrase}"
    report = extract(text)
    assert len(report.recommendations) == 2
    for item in report.recommendations:
        assert item.section == "impression"
        assert item.start >= text.rindex(phrase)
        assert text[item.start:item.end] == item.text
        assert not {"section", "start", "end"} & item.to_dict().keys()
    assert report.impression == "Clear.\n" + phrase


def test_no_cross_header_interval_or_wrong_duplicate():
    report = extract("Findings: Recommend CT.\nImpression: Recommend CT.\nImpression: Normal.")
    item, = report.recommendations
    assert item.start == report.raw_text.rindex("Recommend")
    assert item.section == "impression"


def test_headerless_evidence():
    item, = extract("  Obtain CT in 3 months.  ").recommendations
    assert item.start == 2
    assert item.end == 2 + len(item.text)


def test_shared_negation_does_not_create_an_affirmative_tail():
    for text in ("Recommend against follow-up CT in 3 months.",
                 "We advise against repeat MRI in a week.",
                 "Do not obtain CT in 3 months and MRI in 6 months.",
                 "CT in 3 months and MRI in 6 months are not recommended."):
        report = extract(text)
        assert not report.recommendations and not report.follow_up_candidates
    item, = extract("Recommend against CT, but obtain MRI in 6 months.").recommendations
    assert item.modality == "MRI"


def test_shared_condition_applies_to_both_tests():
    report = extract("If symptoms persist, obtain CT in 3 months and MRI in 6 months.")
    assert len(report.recommendations) == 2
    for item in report.recommendations:
        assert "conditional" in item.review_reasons
        assert report.raw_text[item.start:item.end] == item.text


def test_offset_skips_negated_copy_of_same_words():
    text = "Recommend against MRI in 3 months. MRI in 3 months."
    item, = extract(text).recommendations
    assert item.start == text.rindex("MRI")


def test_coordinated_verbs_preserve_scope():
    positive = extract("If symptoms persist, obtain CT in 3 months and repeat MRI in 6 months.")
    assert len(positive.recommendations) == 2
    assert all("conditional" in r.review_reasons for r in positive.recommendations)
    assert not extract("Do not obtain CT in 3 months and repeat MRI in 6 months.").recommendations
