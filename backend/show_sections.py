import argparse
from pathlib import Path

from app.document_reader import read_markdown_document
from app.section_splitter import split_markdown_sections


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DOCUMENTS_DIR = PROJECT_ROOT / "knowledge_base_docs"


def main():
    parser = argparse.ArgumentParser(
        description="Print the extracted sections of a Markdown document."
    )
    parser.add_argument(
        "filename",
        help="Filename of a Markdown document in knowledge_base_docs.",
    )
    args = parser.parse_args()

    path = DOCUMENTS_DIR / args.filename

    try:
        document = read_markdown_document(path)
        sections = split_markdown_sections(document)
    except (OSError, UnicodeError, ValueError) as error:
        print(f"Could not read document: {error}")
        return

    for section in sections:
        print(
            f"\n{'=' * 60}\n"
            f"File: {section['filename']}\n"
            f"Title: {section['document_title']}\n"
            f"Section {section['section_order']}: {section['heading']}\n"
            f"{'=' * 60}\n"
        )
        print(section["text"])


if __name__ == "__main__":
    main()