from sqlalchemy import select

from app.graph_extraction import EXTRACTION_VERSION, extract_relationships
from app.graph_service import lock_graph_workspace, save_relation
from app.models import Document, DocumentChunk


def build_graph_for_chunk(engine, workspace_id, document_id, chunk_id, client):
    """
    Extract and save relationships for one existing document chunk.

    The caller must authorize workspace access. For API calls, engine must be
    an OwnedWorkspaceEngine.

    Groq is called outside the database write transaction. Before saving, the
    source is checked again so a deleted or changed passage is not used.
    """
    with engine.connect() as connection:
        source = connection.execute(
            select(DocumentChunk.content)
            .join(Document, Document.id == DocumentChunk.document_id)
            .where(
                Document.workspace_id == workspace_id,
                Document.id == document_id,
                Document.status == "ready",
                DocumentChunk.id == chunk_id,
            )
        ).scalar_one_or_none()

    if source is None:
        raise ValueError("Source passage is unavailable in this workspace.")

    # Sends passage text to the configured Groq model.
    relationships = extract_relationships(client, source)

    with engine.begin() as connection:
        lock_graph_workspace(connection, workspace_id)

        current_source = connection.execute(
            select(DocumentChunk.content)
            .join(Document, Document.id == DocumentChunk.document_id)
            .where(
                Document.workspace_id == workspace_id,
                Document.id == document_id,
                Document.status == "ready",
                DocumentChunk.id == chunk_id,
            )
            .with_for_update(read=True, of=(Document, DocumentChunk))
        ).scalar_one_or_none()

        if current_source != source:
            raise ValueError("Source passage changed during extraction.")

        for relationship in relationships:
            save_relation(
                connection,
                workspace_id=workspace_id,
                document_id=document_id,
                chunk_id=chunk_id,
                source_name=relationship["source_name"],
                source_type=relationship["source_type"],
                relation_type=relationship["relation_type"],
                target_name=relationship["target_name"],
                target_type=relationship["target_type"],
                extraction_version=EXTRACTION_VERSION,
            )

    return {
        "document_id": str(document_id),
        "chunk_id": str(chunk_id),
        "relationships_extracted": len(relationships),
    }