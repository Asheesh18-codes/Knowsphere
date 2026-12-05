import test from 'node:test';
import assert from 'node:assert/strict';
import { validateUpload } from '../lib/upload-validation.ts';

const makeFile = (name, contents) => new File([contents], name, { type: 'text/markdown' });
test('accepts a valid Markdown document', async () => {
  assert.equal(await validateUpload(makeFile('09_notes.md', '# Title\n\n## Section\nText')), null);
  assert.equal(await validateUpload(makeFile('09_notes.md', '# Title\r## Section\rText')), null);
});
test('rejects invalid names, size, encoding, and document structure', async () => {
  assert.match(await validateUpload(makeFile('notes.md', '# Title\n## Section')), /filename/i);
  assert.match(await validateUpload(makeFile('09_notes.md', '')), /empty/i);
  assert.match(await validateUpload(makeFile('09_notes.md', 'x'.repeat(1_000_001))), /1 MB/i);
  assert.match(await validateUpload(makeFile('09_notes.md', new Uint8Array([255]))), /UTF-8/i);
  assert.match(await validateUpload(makeFile('09_notes.md', '\ufeff# Title\n## Section\nText')), /title/i);
  assert.match(await validateUpload(makeFile('09_notes.md', '## Section\nText')), /title/i);
  assert.match(await validateUpload(makeFile('09_notes.md', '# Title\n```\n## Not a section\n```')), /section/i);
});
