import { test, expect } from '@playwright/test';

test.use({ baseURL: process.env.KNOWSPHERE_E2E_BASE_URL || 'http://localhost:3101' });

test('workspace creation waits for the initial list and remains visible after switching', async ({ page }) => {
  let releaseList!: () => void;
  const listReady = new Promise<void>(resolve => { releaseList = resolve; });
  await page.route('**/api/**', async route => {
    const path = new URL(route.request().url()).pathname;
    if (path === '/api/auth/me') return route.fulfill({json:{id:'user',email:'user@example.com',csrf_token:'token'}});
    if (path === '/api/workspaces' && route.request().method() === 'GET') {
      await listReady;
      return route.fulfill({json:{workspaces:[]}});
    }
    if (path === '/api/workspaces' && route.request().method() === 'POST') return route.fulfill({status:201,json:{id:'new-id',name:'New workspace'}});
    if (path === '/api/documents') return route.fulfill({json:{documents:[]}});
    if (path === '/api/index/health') return route.fulfill({json:{healthy:true,document_count:0,chunk_count:0,documents_without_chunks:[],missing_documents:[],duplicate_chunk_ids:[],invalid_chunks:[]}});
    return route.fulfill({status:404,json:{detail:'Unexpected request'}});
  });
  await page.goto('/');
  await page.getByLabel('New workspace name').fill('New workspace');
  const create = page.getByRole('button', {name:'Create workspace'});
  await expect(page.getByText('Loading workspaces…')).toBeVisible();
  await expect(create).toBeDisabled();
  releaseList();
  await expect(create).toBeEnabled();
  await create.click();
  await expect(page.getByText('New workspace').first()).toBeVisible();
  await page.getByRole('button', {name:'Switch workspace'}).click();
  await expect(page.getByRole('button', {name:'New workspace'})).toBeVisible();
});
