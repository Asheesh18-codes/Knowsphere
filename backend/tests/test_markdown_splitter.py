from app.markdown_splitter import split_markdown_sections


def test_splits_sections_and_preserves_metadata():
    document = {
        "filename": "notes.md",
        "title": "Database Notes",
        "content": (
            "# Database Notes\n\n"
            "## Indexes\n"
            "Indexes can speed up reads.\n\n"
            "### Write cost\n"
            "Indexes also add work to writes.\n\n"
            "## Queries\n"
            "Measure representative queries.\n"
        ),
    }

    sections = split_markdown_sections(document)

    assert len(sections) == 2

    assert sections[0]["filename"] == "notes.md"
    assert sections[0]["document_title"] == "Database Notes"
    assert sections[0]["heading"] == "Indexes"
    assert sections[0]["section_order"] == 1
    assert "## Indexes" in sections[0]["text"]
    assert "### Write cost" in sections[0]["text"]

    assert sections[1]["heading"] == "Queries"
    assert sections[1]["section_order"] == 2
    assert "Measure representative queries." in sections[1]["text"]