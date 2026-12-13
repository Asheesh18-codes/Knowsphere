import { test, expect } from '@playwright/test';

test('forgot password and reset screens submit the requested values', async ({ page }) => {
  await page.route('**/api/auth/forgot-password', async route => {
    expect(route.request().postDataJSON()).toEqual({ email: 'recovery@example.com' });
    await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ message: 'If a local account exists for that address, a reset email will be sent.' }) });
  });
  await page.route('**/api/auth/reset-password', async route => {
    expect(route.request().postDataJSON()).toEqual({ token: 'a'.repeat(43), password: 'new password for test' });
    await route.fulfill({ status: 200, contentType: 'application/json', body: '{"status":"password_reset"}' });
  });
  await page.goto('/');
  await page.getByRole('button', {name: 'Forgot password?'}).click();
  await page.getByLabel('Email').fill('recovery@example.com');
  await page.getByRole('button', {name: 'Send reset link'}).click();
  await expect(page.getByText('If a local account exists for that address, a reset email will be sent.')).toBeVisible();
  await page.goto('/#reset=' + 'a'.repeat(43));
  await expect(page.getByLabel('New password')).toBeVisible();
  expect(new URL(page.url()).hash).toBe('');
  await page.getByLabel('New password').fill('new password for test');
  await page.getByRole('button', {name: 'Reset password'}).click();
  await expect(page.getByText('Password updated. Sign in with your new password.')).toBeVisible();
});
