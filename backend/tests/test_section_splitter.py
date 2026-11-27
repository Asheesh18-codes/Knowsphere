from app.section_splitter import split_markdown_sections


def test_splits_sections_and_preserves_metadata():
    document = {
        "filename": "notes.md",
        "title": "My Notes",
        "content": (
            "# My Notes\n\n"
            "## First section\n"
            "First section text.\n\n"
            "## Second section\n"
            "Second section text.\n"
        ),
    }

    sections = split_markdown_sections(document)

    assert len(sections) == 2
    assert sections[0]["filename"] == "notes.md"
    assert sections[0]["document_title"] == "My Notes"
    assert sections[0]["heading"] == "First section"
    assert sections[0]["section_order"] == 1
    assert "First section text." in sections[0]["text"]
    assert sections[1]["heading"] == "Second section"
    assert sections[1]["section_order"] == 2


def test_does_not_split_on_heading_inside_code_block():
    document = {
        "filename": "code.md",
        "title": "Code Example",
        "content": (
            "# Code Example\n\n"
            "## Example\n"
            "```markdown\n"
            "## This is code, not a section\n"
            "```\n"
        ),
    }

    sections = split_markdown_sections(document)

    assert len(sections) == 1
    assert sections[0]["heading"] == "Example"
    assert "## This is code, not a section" in sections[0]["text"]