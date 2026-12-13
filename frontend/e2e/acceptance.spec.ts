import { test as base, expect } from '@playwright/test';
import { randomUUID } from 'node:crypto';
import { requireIsolatedBackend } from '../lib/browser-test-isolation';
import { cleanupBrowserDocument } from '../lib/browser-test-cleanup';

const test = base.extend<{ testFilename: string }>({
  testFilename: async ({ request }, use) => {
    const filename = `98_acceptance_${randomUUID().replaceAll('-', '')}.md`;
    try {
      await use(filename);
    } finally {
      await cleanupBrowserDocument(request, filename);
    }
  },
});

test('two users cannot read, delete, or search each other’s workspace', async ({ page, request, testFilename: filename }) => {
  const identity = await requireIsolatedBackend(request);
  await page.goto('/');
  await page.getByLabel('Email').fill(identity.email);
  await page.getByLabel('Password').fill('Browser test password 123!');
  await page.getByRole('button', {name:'Sign in', exact:true}).click();
  await page.getByRole('button', {name:'browser test'}).click();
  await page.getByRole('button', {name:/Documents/}).click();
  await page.locator('input[type=file]').setInputFiles({name:filename,mimeType:'text/markdown',buffer:Buffer.from('# Private\n\n## Evidence\nPrivate alpha evidence.\n')});
  await page.getByRole('button', {name:'Upload and index'}).click();
  await expect(page.getByText(`${filename} is ready`, {exact:false})).toBeVisible({timeout:30_000});
  await page.getByRole('button', {name:'Sign out'}).click();
  await page.getByRole('button', {name:'New to KnowSphere? Create an account'}).click();
  const secondEmail = `second-${randomUUID().replaceAll('-', '')}@example.com`;
  await page.getByLabel('Email').fill(secondEmail);
  await page.getByRole('button', {name:'Create account', exact:true}).click();
  let token: string | null = null;
  await expect.poll(async()=>{ token = (await (await request.get('http://127.0.0.1:8001/__browser_test_verification', {params:{email:secondEmail}})).json()).token; return token; }).toBeTruthy();
  await page.goto('/#verify=' + token);
  await page.getByLabel('New password').fill('Second browser password 123!');
  await page.getByRole('button', {name:'Verify and create account'}).click();
  await page.getByLabel('Email').fill(secondEmail);
  await page.getByLabel('Password').fill('Second browser password 123!');
  await page.getByRole('button', {name:'Sign in', exact:true}).click();
  await page.getByLabel('New workspace name').fill('Second workspace');
  await page.getByRole('button', {name:'Create workspace'}).click();
  await page.getByRole('button', {name:/Documents/}).click();
  await expect(page.getByText(filename)).toHaveCount(0);
  const statuses = await page.evaluate(async ({workspace, filename}) => {
    const me = await (await fetch('/api/auth/me')).json();
    const headers = {'X-Workspace-ID':workspace, 'X-CSRF-Token':me.csrf_token};
    const list = await fetch('/api/documents', {headers});
    const preview = await fetch(`/api/documents/${encodeURIComponent(filename)}`, {headers});
    const del = await fetch(`/api/documents/${encodeURIComponent(filename)}`, {method:'DELETE',headers});
    const ask = await fetch('/api/ask', {method:'POST', headers:{...headers,'Content-Type':'application/json'},body:JSON.stringify({question:'What is the private evidence?'})});
    return [list.status,preview.status,del.status,ask.status];
  }, {workspace:identity.workspace_id, filename});
  expect(statuses).toEqual([404,404,404,404]);

});

test('ambiguous question shows clarification feedback', async ({ page, request, testFilename: filename }) => {
  const identity = await requireIsolatedBackend(request);
  await page.goto('/');
  await page.getByLabel('Email').fill(identity.email);
  await page.getByLabel('Password').fill('Browser test password 123!');
  await page.getByRole('button', {name:'Sign in', exact:true}).click();
  await page.getByRole('button', {name:'browser test'}).click();
  await page.getByRole('button', {name:/Documents/}).click();
  await page.locator('input[type=file]').setInputFiles({name:filename,mimeType:'text/markdown',buffer:Buffer.from('# Evidence\n\n## Details\nA test passage.\n')});
  await page.getByRole('button', {name:'Upload and index'}).click();
  await expect(page.getByText(`${filename} is ready`, {exact:false})).toBeVisible({timeout:30_000});
  await page.getByRole('button', {name:'Ask your knowledge'}).click();
  await page.getByLabel('Ask a question').fill('What should I do?');
  await page.getByRole('button', {name:'Send question'}).click();
  await expect(page.getByText('More context needed to answer.')).toBeVisible();

});

test('removes an uploaded test document after a simulated failure', async ({ page, request, testFilename: filename }) => {
  const identity = await requireIsolatedBackend(request);
  await page.goto('/');
  await page.getByLabel('Email').fill(identity.email);
  await page.getByLabel('Password').fill('Browser test password 123!');
  await page.getByRole('button', {name:'Sign in', exact:true}).click();
  await page.getByRole('button', {name:'browser test'}).click();
  await page.getByRole('button', {name:/Documents/}).click();
  await page.locator('input[type=file]').setInputFiles({name:filename,mimeType:'text/markdown',buffer:Buffer.from('# Cleanup\n\n## Evidence\nTemporary test evidence.\n')});
  await page.getByRole('button', {name:'Upload and index'}).click();
  await expect(page.getByText(`${filename} is ready`, {exact:false})).toBeVisible({timeout:30_000});
  let failureObserved = false;
  try {
    throw new Error('Simulated test failure');
  } catch (error) {
    failureObserved = error instanceof Error && error.message === 'Simulated test failure';
  } finally {
    await cleanupBrowserDocument(request, filename);
  }
  expect(failureObserved).toBe(true);
  await page.reload();
  await page.getByRole('button', {name:'browser test'}).click();
  await page.getByRole('button', {name:/Documents/}).click();
  await expect(page.getByRole('button', {name:`Delete ${filename}`})).toHaveCount(0);
});
