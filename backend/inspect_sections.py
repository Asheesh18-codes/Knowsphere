from pathlib import Path

from app.document_reader import read_markdown_document
from app.section_splitter import split_markdown_sections


# Locate the documents relative to this script, not the terminal's location.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DOCUMENTS_DIR = PROJECT_ROOT / "knowledge_base_docs"


def main():
    if not DOCUMENTS_DIR.is_dir():
        print(f"Document folder not found: {DOCUMENTS_DIR}")
        return

    # Select the eight numbered Markdown files, excluding README.md.
    document_paths = sorted(DOCUMENTS_DIR.glob("[0-9][0-9]_*.md"))

    if not document_paths:
        print(f"No numbered Markdown files found in: {DOCUMENTS_DIR}")
        return

    print(f"Found {len(document_paths)} numbered documents.\n")

    total_sections = 0

    for path in document_paths:
        try:
            document = read_markdown_document(path)
            sections = split_markdown_sections(document)
        except (OSError, UnicodeError, ValueError) as error:
            print(f"ERROR reading {path.name}: {error}\n")
            continue

        total_sections += len(sections)

        print(f"Document: {document['title']}")
        print(f"File: {document['filename']}")
        print(f"Sections: {len(sections)}")

        if not sections:
            print("  WARNING: No sections found.")

        for section in sections:
            character_count = len(section["text"])
            print(
                f"  {section['section_order']}. {section['heading']}"
                f" ({character_count} characters)"
            )

        print()

    print(f"Total sections: {total_sections}")


if __name__ == "__main__":
    main()