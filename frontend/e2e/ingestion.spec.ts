import { test, expect } from '@playwright/test';
import { randomUUID } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { requireIsolatedBackend } from '../lib/browser-test-isolation';

test.beforeEach(async ({ request, page }) => {
  const identity = await requireIsolatedBackend(request);
  await page.goto('/');
  await page.getByLabel('Email').fill(identity.email);
  await page.getByLabel('Password').fill('Browser test password 123!');
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  const loaded = page.waitForResponse(response => response.url().endsWith('/api/documents'));
  await page.getByRole('button', { name: 'browser test' }).click();
  await loaded;
});

function makeTestFile() {
  const filename = `98_browser_lifecycle_${randomUUID().replaceAll('-', '')}.md`;
  return { filename, file: { name: filename, mimeType: 'text/markdown', buffer: Buffer.from('# Browser lifecycle\n\n## Evidence\nThe unique browser test signal.\n') } };
}

test('upload, preview, cite, and delete a document', async ({ page }) => {
  const { filename, file } = makeTestFile();
  await page.getByRole('button', { name: /Documents/ }).click();
  await page.locator('input[type=file]').setInputFiles(file);
  await expect(page.getByText('Ready to upload.', { exact: false })).toBeVisible();
  await page.getByRole('button', { name: 'Upload and index' }).click();
  await expect(page.getByText(`${filename} is ready`, { exact: false })).toBeVisible({ timeout: 30_000 });
  await expect(page.getByRole('button', { name: new RegExp(`browser lifecycle.*${filename}`, 'i') })).toContainText(/Markdown.*Added/);
  await page.getByRole('button', { name: new RegExp(`browser lifecycle.*${filename}`, 'i') }).click();
  await expect(page.getByRole('dialog')).toContainText('The unique browser test signal.');
  await page.getByRole('button', { name: 'Close preview' }).click();
  await page.getByRole('button', { name: 'Ask your knowledge' }).click();
  await page.getByLabel('Search scope').selectOption('selected');
  await page.getByLabel(filename.replace(/^\d+_/, '').replace(/\.md$/, '').replaceAll('_', ' ')).check();
  await page.getByLabel('Ask a question').fill('What is the browser test signal?');
  await page.getByRole('button', { name: 'Send question' }).click();
  await expect(page.getByRole('button', { name: 'S1', exact: true })).toBeVisible();
  await expect(page.getByText('The unique browser test signal.', { exact: false })).toBeVisible();
  await expect(page.locator('.source-file')).toHaveText(filename);
  await page.getByRole('button', { name: /Documents/ }).click();
  page.once('dialog', dialog => dialog.accept());
  await page.getByRole('button', { name: `Delete ${filename}` }).click();
  await expect(page.getByText(`${filename} deleted.`)).toBeVisible();
  await expect(page.getByRole('button', { name: `Delete ${filename}` })).toHaveCount(0);
});

test('validates files before upload and handles an uncertain result', async ({ page }) => {
  const { filename, file } = makeTestFile();
  await page.getByRole('button', { name: /Documents/ }).click();
  await page.locator('input[type=file]').setInputFiles({ ...file, name: 'invalid.md' });
  await expect(page.locator('.upload-panel')).toContainText('Use a filename like 09_my_notes.md');
  await expect(page.getByRole('button', { name: 'Upload and index' })).toHaveCount(0);
  await page.locator('input[type=file]').setInputFiles(file);
  await page.route('**/api/documents/upload', route => route.abort());
  await page.getByRole('button', { name: 'Upload and index' }).click();
  await expect(page.getByText('The upload result is unknown.', { exact: false })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Refresh library' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Upload and index' })).toHaveCount(0);
});

test('reports an incomplete refresh and recovers when health returns', async ({ page }) => {
  const { filename, file } = makeTestFile();
  await page.route('**/api/index/health', route => route.fulfill({ status: 503, body: '{}' }));
  await page.getByRole('button', { name: /Documents/ }).click();
  await page.getByRole('button', { name: 'Refresh workspace' }).click();
  await expect(page.locator('.notice.error')).toContainText('Index health could not be refreshed');
  await page.locator('input[type=file]').setInputFiles(file);
  await page.getByRole('button', { name: 'Upload and index' }).click();
  await expect(page.locator('.upload-panel')).toContainText('workspace refresh was incomplete');
  await expect(page.getByRole('button', { name: `Delete ${filename}` })).toBeVisible();
  await page.unroute('**/api/index/health');
  await page.getByRole('button', { name: 'Refresh workspace' }).click();
  await expect(page.getByRole('heading', { name: 'Your index is healthy' })).toBeVisible();
  page.once('dialog', dialog => dialog.accept());
  await page.getByRole('button', { name: `Delete ${filename}` }).click();
  await expect(page.getByText(`${filename} deleted.`)).toBeVisible();
});


for (const type of ['txt', 'pdf'] as const) {
  test(`${type.toUpperCase()} upload, preview, cite, and delete`, async ({ page }) => {
    const filename = `browser_${randomUUID().replaceAll('-', '')}.${type}`;
    const file = type === 'pdf'
      ? {name:filename, mimeType:'application/pdf', buffer:readFileSync(join(process.cwd(), 'e2e/fixtures/two-pages.pdf'))}
      : {name:filename, mimeType:'text/plain', buffer:Buffer.from('The unique TXT browser evidence.')};
    await page.getByRole('button', {name:/Documents/}).click();
    await page.locator('input[type=file]').setInputFiles(file);
    await page.getByRole('button', {name:'Upload and index'}).click();
    await expect(page.getByText(`${filename} is ready`, {exact:false})).toBeVisible({timeout:30_000});
    await page.getByRole('button', {name:new RegExp(filename, 'i')}).first().click();
    await expect(page.getByRole('dialog')).toContainText(type === 'pdf' ? 'First PDF page has the alpha signal.' : 'The unique TXT browser evidence.');
    await page.getByRole('button', {name:'Close preview'}).click();
    await page.getByRole('button', {name:'Ask your knowledge'}).click();
    await page.getByLabel('Search scope').selectOption('selected');
    await page.getByLabel(filename.replace(/\.(txt|pdf)$/, '').replaceAll('_', ' ')).check();
    await page.getByLabel('Ask a question').fill('What is the evidence?');
    await page.getByRole('button', {name:'Send question'}).click();
    await expect(page.getByRole('button', {name:'S1', exact:true})).toBeVisible();
    await expect(page.locator('.source-file')).toContainText(filename);
    if (type === 'pdf') {
      const source = await page.locator('.source-file').innerText();
      expect(source).toMatch(/Page [12]/);
      await expect(page.locator('.passage')).toContainText(
        source.includes('Page 1') ? 'First PDF page has the alpha signal.' : 'Second PDF page has the beta signal.'
      );
    }
    await page.getByRole('button', {name:/Documents/}).click();
    page.once('dialog', dialog => dialog.accept());
    await page.getByRole('button', {name:`Delete ${filename}`}).click();
    await expect(page.getByText(`${filename} deleted.`)).toBeVisible();
  });
}


test('reports pages without extractable PDF text after upload and preview', async ({ page }) => {
  const filename = `mixed_${randomUUID().replaceAll('-', '')}.pdf`;
  const buffer = readFileSync(join(process.cwd(), 'e2e/fixtures/mixed-pages.pdf'));
  await page.getByRole('button', {name:/Documents/}).click();
  await page.locator('input[type=file]').setInputFiles({name:filename, mimeType:'application/pdf', buffer});
  await page.getByRole('button', {name:'Upload and index'}).click();
  await expect(page.locator('.upload-panel')).toContainText('No text could be extracted from page 2');
  await page.getByRole('button', {name:new RegExp(filename, 'i')}).first().click();
  await expect(page.getByRole('dialog')).toContainText('No text could be extracted from page 2');
  await expect(page.getByRole('dialog')).toContainText('[No extractable text on this page]');
  await page.getByRole('button', {name:'Close preview'}).click();
  page.once('dialog', dialog => dialog.accept());
  await page.getByRole('button', {name:`Delete ${filename}`}).click();
  await expect(page.getByText(`${filename} deleted.`)).toBeVisible();
});
