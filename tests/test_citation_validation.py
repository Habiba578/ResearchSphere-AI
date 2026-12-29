from research_system.agents.summarization import (
    convert_numeric_to_source_ids,
    convert_source_ids_to_numeric,
    ensure_references,
    find_invalid_citations,
    find_invalid_source_ids,
)


def test_valid_inline_citations_are_accepted():
    sources = [
        {"title": "Paper One"},
        {"title": "Paper Two"},
        {"title": "Paper Three"},
    ]

    report = "Finding A [1]. Finding B [2, 3]."

    assert find_invalid_citations(report, sources) == []


def test_out_of_range_citations_are_detected():
    sources = [
        {"title": "Paper One"},
        {"title": "Paper Two"},
    ]

    report = "Finding A [1]. Finding B [3]. Finding C [7]."

    assert find_invalid_citations(report, sources) == [3, 7]


def test_zero_citation_is_detected():
    sources = [{"title": "Paper One"}]

    assert find_invalid_citations("Finding [0].", sources) == [0]


def test_references_section_is_not_scanned_as_inline_citations():
    sources = [{"title": "Paper One"}]

    report = (
        "Finding supported by [1].\n\n"
        "## References\n\n"
        "10.1234/example [7]"
    )

    assert find_invalid_citations(report, sources) == []


def test_invalid_citations_add_warning_without_renumbering():
    sources = [
        {"title": "Paper One", "url": "https://example.com/one"},
        {"title": "Paper Two", "url": "https://example.com/two"},
    ]

    report = "Finding A [1]. Finding B [5]."
    result = ensure_references(report, sources)

    assert "Finding B [5]" in result
    assert "## Citation Validation" in result
    assert "[5]" in result
    assert "No automatic renumbering was performed." in result
    assert "1. Paper One." in result
    assert "2. Paper Two." in result


def test_valid_report_does_not_get_warning_section():
    sources = [{"title": "Paper One"}]

    result = ensure_references("Finding A [1].", sources)

    assert "## Citation Validation" not in result
    assert "## References" in result
    from research_system.agents.summarization import (
    convert_numeric_to_source_ids,
    convert_source_ids_to_numeric,
    find_invalid_source_ids,
)


def test_source_ids_convert_to_correct_numeric_citations():
    sources = [
        {"source_id": "SOURCE_1", "title": "Paper One"},
        {"source_id": "SOURCE_2", "title": "Paper Two"},
        {"source_id": "SOURCE_3", "title": "Paper Three"},
    ]

    report = "Finding A [SOURCE_3]. Finding B [SOURCE_1, SOURCE_2]."

    result = convert_source_ids_to_numeric(report, sources)

    assert "Finding A [3]" in result
    assert "Finding B [1, 2]" in result


def test_unknown_source_id_is_detected():
    sources = [
        {"source_id": "SOURCE_1", "title": "Paper One"},
        {"source_id": "SOURCE_2", "title": "Paper Two"},
    ]

    report = "Finding A [SOURCE_1]. Finding B [SOURCE_9]."

    assert find_invalid_source_ids(report, sources) == ["SOURCE_9"]


def test_numeric_citations_convert_back_to_source_ids_for_revision():
    sources = [
        {"source_id": "SOURCE_1", "title": "Paper One"},
        {"source_id": "SOURCE_2", "title": "Paper Two"},
    ]

    report = (
        "Finding A [1]. Finding B [2].\n\n"
        "## References\n\n"
        "1. Paper One.\n"
        "2. Paper Two."
    )

    result = convert_numeric_to_source_ids(report, sources)

    assert "Finding A [SOURCE_1]" in result
    assert "Finding B [SOURCE_2]" in result
    assert "1. Paper One." in result
    assert "2. Paper Two." in result


def test_ensure_references_converts_ids_and_preserves_canonical_order():
    sources = [
        {
            "source_id": "SOURCE_1",
            "title": "Paper One",
            "url": "https://example.com/one",
        },
        {
            "source_id": "SOURCE_2",
            "title": "Paper Two",
            "url": "https://example.com/two",
        },
    ]

    report = (
        "Finding about Paper Two [SOURCE_2]. "
        "Finding about Paper One [SOURCE_1]."
    )

    result = ensure_references(report, sources)

    assert "Paper Two [2]" in result
    assert "Paper One [1]" in result
    assert "1. Paper One." in result
    assert "2. Paper Two." in result
    assert "Citation Validation" not in result
