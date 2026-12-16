export type CitationPassage = {
  text: string;
  heading?: string | null;
  page_number?: number | null;
};

export type PassageMatch = {
  start: number;
  end: number;
};

export function findPassage(
  content: string,
  filename: string,
  citation: CitationPassage,
): PassageMatch | null {
  const text = citation.text;

  if (!text || !text.trim()) {
    return null;
  }

  let searchStart = 0;
  let searchEnd = content.length;

  // PDF text is stored with page markers by the backend.
  if (filename.toLowerCase().endsWith(".pdf") && citation.page_number) {
    const marker = `--- Page ${citation.page_number} ---`;
    const markerPosition = content.indexOf(marker);

    if (
      markerPosition === -1 ||
      content.indexOf(marker, markerPosition + marker.length) !== -1
    ) {
      return null;
    }

    searchStart = markerPosition + marker.length;

    const nextPage = content
      .slice(searchStart)
      .search(/\n\n--- Page \d+ ---\n/);

    if (nextPage !== -1) {
      searchEnd = searchStart + nextPage;
    }
  }

  const start = content.indexOf(text, searchStart);

  if (start === -1 || start + text.length > searchEnd) {
    return null;
  }

  const nextMatch = content.indexOf(text, start + 1);

  // Do not highlight a passage if more than one location matches.
  if (nextMatch !== -1 && nextMatch + text.length <= searchEnd) {
    return null;
  }

  return { start, end: start + text.length };
}