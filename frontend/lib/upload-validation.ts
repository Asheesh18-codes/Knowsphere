export const MAX_UPLOAD_BYTES = 1_000_000;

export async function validateUpload(file: File): Promise<string | null> {
  if (!/^\d{2}_[A-Za-z0-9_-]+\.md$/.test(file.name)) return 'Use a filename like 09_my_notes.md: two digits, an underscore, and a Markdown name.';
  if (!file.size) return 'The file is empty.';
  if (file.size > MAX_UPLOAD_BYTES) return 'The file must be no larger than 1 MB.';
  let text: string;
  try { text = new TextDecoder('utf-8', { fatal: true }).decode(await file.arrayBuffer()); }
  catch { return 'The Markdown file must use UTF-8 encoding.'; }
  if (!text.split(/\r?\n/).some(line => line.startsWith('# ') && line.slice(2).trim())) return 'Add a level-one title, such as # My document.';
  let fenced = false;
  let hasSection = false;
  for (const line of text.split(/\r?\n/)) {
    if (/^\s*(`{3,}|~{3,})/.test(line)) fenced = !fenced;
    if (!fenced && /^##\s+/.test(line)) hasSection = true;
  }
  if (!hasSection) return 'Add at least one section using a ## heading.';
  return null;
}
