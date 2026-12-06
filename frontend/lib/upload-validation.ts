export const MAX_UPLOAD_BYTES = 1_000_000;

export async function validateUpload(file: File): Promise<string | null> {
  const markdown = /^\d{2}_[A-Za-z0-9_-]+\.md$/.test(file.name);
  const other = /^[A-Za-z0-9][A-Za-z0-9 _.-]{0,180}\.(txt|pdf)$/i.test(file.name);
  if (!markdown && !other) return 'Use a filename like 09_my_notes.md, notes.txt, or report.pdf.';
  if (!file.size) return 'The file is empty.';
  if (file.size > MAX_UPLOAD_BYTES) return 'The file must be no larger than 1 MB.';
  if (/\.pdf$/i.test(file.name)) return null; // The server validates and extracts the PDF.
  let text: string;
  // Preserve the BOM: Python's UTF-8 decoder does not remove it either.
  try { text = new TextDecoder('utf-8', { fatal: true, ignoreBOM: true }).decode(await file.arrayBuffer()); }
  catch { return markdown ? 'The Markdown file must use UTF-8 encoding.' : 'The text file must use UTF-8 encoding.'; }
  if (text.includes('\0')) return 'The document contains unsupported null characters.';
  if (!text.trim()) return 'The document contains no text.';
  if (!markdown) return null;
  const lines = text.split(/\r\n|[\n\r\v\f\x1c-\x1e\x85\u2028\u2029]/);
  if (!lines.some(line => line.startsWith('# ') && line.slice(2).trim())) return 'Add a level-one title, such as # My document.';
  let fenced = false;
  let hasSection = false;
  for (const line of lines) {
    if (/^\s*(`{3,}|~{3,})/.test(line)) fenced = !fenced;
    if (!fenced && /^##\s+/.test(line)) hasSection = true;
  }
  if (!hasSection) return 'Add at least one section using a ## heading.';
  return null;
}
