import json
from pathlib import Path

from app.chunk_builder import build_chunks
from app.document_reader import read_markdown_document
from app.section_splitter import split_markdown_sections


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DOCUMENTS_DIR = PROJECT_ROOT / "knowledge_base_docs"
OUTPUT_PATH = Path(__file__).resolve().parent / "data" / "chunks.json"


def main():
    document_paths = sorted(DOCUMENTS_DIR.glob("[0-9][0-9]_*.md"))

    if not document_paths:
        raise SystemExit(f"No numbered Markdown files found in: {DOCUMENTS_DIR}")

    all_chunks = []

    for path in document_paths:
        try:
            document = read_markdown_document(path)
            sections = split_markdown_sections(document)
            chunks = build_chunks(sections)
        except (OSError, UnicodeError, ValueError, KeyError) as error:
            raise SystemExit(f"Could not process {path.name}: {error}") from error

        if not chunks:
            raise SystemExit(f"No sections found in {path.name}; nothing was saved.")

        all_chunks.extend(chunks)
        print(f"{path.name}: {len(chunks)} chunks")

    chunk_ids = [chunk["chunk_id"] for chunk in all_chunks]
    if len(chunk_ids) != len(set(chunk_ids)):
        raise SystemExit("Duplicate chunk IDs found; nothing was saved.")

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(
        json.dumps(all_chunks, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print(f"\nPrepared {len(all_chunks)} chunks from {len(document_paths)} documents.")
    print(f"Saved to: {OUTPUT_PATH}")


if __name__ == "__main__":
    main()