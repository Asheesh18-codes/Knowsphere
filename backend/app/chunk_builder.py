import hashlib
import json


CHUNKING_VERSION = "section-v1"


def build_chunks(sections: list[dict], version: str = CHUNKING_VERSION) -> list[dict]:
    """Turn sections into chunks with deterministic identifiers."""
    chunks = []

    for section in sections:
        # Include the document and section context in the text to embed.
        embedding_text = (
            f"Document: {section['document_title']}\n"
            f"Section: {section['heading']}\n\n"
            f"{section['text']}"
        )

        # The same inputs produce the same ID. If the content or its
        # position changes, the ID changes.
        identity = {
            "version": version,
            "filename": section["filename"],
            "section_order": section["section_order"],
            "heading": section["heading"],
            "text": section["text"],
        }

        identity_json = json.dumps(
            identity,
            ensure_ascii=False,
            sort_keys=True,
        )

        chunk_id = hashlib.sha256(
            identity_json.encode("utf-8")
        ).hexdigest()

        chunks.append(
            {
                "chunk_id": chunk_id,
                "chunking_version": version,
                "filename": section["filename"],
                "document_title": section["document_title"],
                "heading": section["heading"],
                "section_order": section["section_order"],
                "text": section["text"],
                "embedding_text": embedding_text,
            }
        )

    return chunks