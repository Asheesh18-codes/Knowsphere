export type CitationTarget = {
  filename: string;
  document_id?: string | null;
  chunk_id?: string | null;
  deleted?: boolean;
};

export function citationHref(source: CitationTarget): string | null {
  if (source.deleted || !source.document_id || !source.chunk_id) {
    return null;
  }

  const params = new URLSearchParams({
    file: source.filename,
    documentId: source.document_id,
    chunk: source.chunk_id,
  });

  return `/reader?${params.toString()}`;
}