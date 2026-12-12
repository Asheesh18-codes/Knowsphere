import { test, expect } from '@playwright/test';
import { randomUUID } from 'node:crypto';
import { requireIsolatedBackend } from '../lib/browser-test-isolation';

test('conversation history survives reload and supports follow-up citations', async ({ page, request }) => {
  const identity = await requireIsolatedBackend(request);
  await page.addInitScript(() => {
    Object.defineProperty(navigator, 'clipboard', {value: {writeText: async (text: string) => { (window as any).__copiedAnswer = text; }}});
  });
  await page.goto('/');
  await page.getByLabel('Email').fill(identity.email);
  await page.getByLabel('Password').fill('Browser test password 123!');
  await page.getByRole('button', {name:'Sign in', exact:true}).click();
  await page.getByRole('button', {name:'browser test'}).click();
  await page.getByRole('button', {name:/Documents/}).click();
  const filename=`98_chat_${randomUUID().replaceAll('-', '')}.md`;
  await page.locator('input[type=file]').setInputFiles({name:filename,mimeType:'text/markdown',buffer:Buffer.from('# Chat\n\n## Evidence\nConversation evidence is here.')});
  await page.getByRole('button', {name:'Upload and index'}).click();
  await expect(page.getByText(`${filename} is ready`, {exact:false})).toBeVisible({timeout:30_000});
  await page.getByRole('button', {name:'Ask your knowledge'}).click();
  await page.getByLabel('Ask a question').fill('Explain the evidence');
  await page.getByRole('button', {name:'Send question'}).click();
  await expect(page.getByText('The evidence is in the document', {exact:false})).toHaveCount(1);
  await page.getByRole('button', {name:'Copy answer'}).click();
  await expect.poll(() => page.evaluate(() => (window as any).__copiedAnswer)).toBe('The evidence is in the document [S1].');
  await expect(page.getByText('Answer copied.')).toBeVisible();
  await page.getByLabel('Ask a question').fill('What are its limitations?');
  await page.getByRole('button', {name:'Send question'}).click();
  await expect(page.getByText('The evidence is in the document', {exact:false})).toHaveCount(2);
  await page.reload();
  await page.getByRole('button', {name:'browser test'}).click();
  await page.getByRole('button', {name:'Explain the evidence'}).click();
  await expect(page.getByText('What are its limitations?')).toBeVisible();
  await expect(page.getByText('The evidence is in the document', {exact:false})).toHaveCount(2);
  await page.getByRole('button', {name:'S1', exact:true}).first().click();
  await expect(page.locator('.source-file')).toHaveText(filename);
  await page.getByLabel('Ask a question').fill('Browser test forced failure');
  await page.getByRole('button', {name:'Send question'}).click();
  await expect(page.locator('.notice.error')).toBeVisible();
  await page.reload();
  await page.getByRole('button', {name:'browser test'}).click();
  await page.getByRole('button', {name:'Explain the evidence'}).click();
  await expect(page.getByLabel('Ask a question')).toHaveValue('Browser test forced failure');
  await page.getByRole('button', {name:/Documents/}).click();
  page.once('dialog', dialog => dialog.accept());
  await page.getByRole('button', {name:`Delete ${filename}`}).click();
  await expect(page.getByText(`${filename} deleted.`)).toBeVisible();
  await page.getByRole('button', {name:'Ask your knowledge'}).click();
  await expect(page.getByText('This answer uses a deleted source', {exact:false})).toHaveCount(2);
  await expect(page.getByText('The evidence is in the document', {exact:false})).toHaveCount(2);
  await page.getByRole('button', {name:'S1', exact:true}).first().click();
  await expect(page.getByText('This source passage was deleted.')).toBeVisible();
  page.once('dialog', dialog => dialog.accept());
  await page.getByRole('button', {name:'Remove answer'}).first().click();
  await expect(page.getByText('This answer was removed.')).toBeVisible();
  await expect(page.getByText('This answer uses a deleted source', {exact:false})).toHaveCount(1);
  await expect(page.getByLabel('Ask a question')).toHaveValue('Browser test forced failure');
});


test('shows and restores insufficient evidence feedback', async ({ page, request }) => {
  const identity = await requireIsolatedBackend(request);
  await page.goto('/');
  await page.getByLabel('Email').fill(identity.email);
  await page.getByLabel('Password').fill('Browser test password 123!');
  await page.getByRole('button', {name:'Sign in', exact:true}).click();
  await page.getByRole('button', {name:'browser test'}).click();
  await page.getByLabel('Ask a question').fill('What is the population of Mars?');
  await page.getByRole('button', {name:'Send question'}).click();
  await expect(page.getByText('Not enough evidence in the selected documents.', {exact:false})).toBeVisible();
  await page.reload();
  await page.getByRole('button', {name:'browser test'}).click();
  await page.getByRole('button', {name:'What is the population of Mars?'}).click();
  await expect(page.getByText('Not enough evidence in the selected documents.', {exact:false})).toBeVisible();
});


test('empty workspace returns a saved insufficient-evidence response', async ({ page, request }) => {
  const identity = await requireIsolatedBackend(request);
  await page.goto('/');
  await page.getByLabel('Email').fill(identity.email);
  await page.getByLabel('Password').fill('Browser test password 123!');
  await page.getByRole('button', {name:'Sign in', exact:true}).click();
  await page.getByLabel('New workspace name').fill(`Empty ${randomUUID()}`);
  await page.getByRole('button', {name:'Create workspace'}).click();
  await page.getByLabel('Ask a question').fill('What is the budget?');
  await page.getByRole('button', {name:'Send question'}).click();
  await expect(page.getByText('Not enough evidence in the selected documents.', {exact:false})).toBeVisible();
  await expect(page.getByText('I could not find any searchable passages', {exact:false})).toBeVisible();
});
