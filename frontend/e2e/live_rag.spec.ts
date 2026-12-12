import { test, expect } from '@playwright/test';
import { randomUUID } from 'node:crypto';
import { requireIsolatedBackend } from '../lib/browser-test-isolation';

test('live model answers a question from an uploaded document', async ({ page, request }) => {
  test.skip(process.env.KNOWSPHERE_BROWSER_LIVE !== '1', 'Requires explicit live-provider test server');
  const identity = await requireIsolatedBackend(request);
  const details = await (await request.get('http://127.0.0.1:8001/__browser_test_identity')).json();
  expect(details.provider).toBe('live');
  await page.goto('/');
  await page.getByLabel('Email').fill(identity.email);
  await page.getByLabel('Password').fill('Browser test password 123!');
  await page.getByRole('button', {name:'Sign in', exact:true}).click();
  await page.getByRole('button', {name:'browser test'}).click();
  const filename=`98_live_${randomUUID().replaceAll('-', '')}.md`;
  await page.getByRole('button', {name:/Documents/}).click();
  await page.locator('input[type=file]').setInputFiles({name:filename,mimeType:'text/markdown',buffer:Buffer.from('# Birch Bridge\n\n## Opening time\nThe Birch Bridge opens at 06:20 each weekday.\n')});
  await page.getByRole('button', {name:'Upload and index'}).click();
  await expect(page.getByText(`${filename} is ready`, {exact:false})).toBeVisible({timeout:90_000});
  await page.getByRole('button', {name:'Ask your knowledge'}).click();
  await page.getByLabel('Search scope').selectOption('selected');
  await page.getByLabel(filename.replace(/^\d+_/, '').replace(/\.md$/, '').replaceAll('_', ' ')).check();
  await page.getByLabel('Ask a question').fill('What time does the Birch Bridge open on weekdays?');
  await page.getByRole('button', {name:'Send question'}).click();
  await expect(page.locator('.answer-text')).toContainText('06:20', {timeout:90_000});
  await page.getByRole('button', {name:'S1', exact:true}).click();
  await expect(page.locator('.source-file')).toContainText(filename);
  await expect(page.locator('.passage')).toContainText('The Birch Bridge opens at 06:20 each weekday.');
});
