import { test, expect } from '@playwright/test';
import { randomUUID } from 'node:crypto';
import { requireIsolatedBackend } from '../lib/browser-test-isolation';

test('register, create a private workspace, sign out, and sign in again', async ({ page, request }) => {
  await requireIsolatedBackend(request);
  const email = `new-${randomUUID().replaceAll('-', '')}@example.com`;
  const password = 'New browser test password 123!';
  await page.goto('/');
  await page.getByRole('button', { name: 'New to KnowSphere? Create an account' }).click();
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Password').fill(password);
  await page.getByRole('button', { name: 'Create account', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Choose a workspace.' })).toBeVisible();
  await page.getByLabel('New workspace name').fill('Private notes');
  await page.getByRole('button', { name: 'Create workspace' }).click();
  await expect(page.getByText('Private notes').first()).toBeVisible();
  await page.getByRole('button', { name: 'Sign out' }).click();
  await expect(page.getByRole('heading', { name: 'Welcome back.' })).toBeVisible();
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Password').fill(password);
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Private notes' })).toBeVisible();
});
