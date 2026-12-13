import { test, expect } from '@playwright/test';
import { requireIsolatedBackend } from '../lib/browser-test-isolation';

test('Google link preserves a local workspace and later signs into it', async ({page, request}) => {
  test.skip(process.env.KNOWSPHERE_BROWSER_SUPABASE_STUB !== '1', 'Requires isolated mock Supabase provider');
  const identity=await requireIsolatedBackend(request);
  const testServer=await (await request.get('http://127.0.0.1:8001/__browser_test_identity')).json();
  expect(testServer.supabase_stub).toBe(true);
  await page.route('https://example.supabase.co/auth/v1/**', async route => {
    const url=new URL(route.request().url());
    if(url.pathname.endsWith('/authorize')){
      await route.fulfill({status:302,headers:{location:'http://localhost:3101/?code=browser-test-code'}});
    } else if(url.pathname.endsWith('/token')){
      await route.fulfill({status:200,headers:{'access-control-allow-origin':'*','content-type':'application/json'},body:JSON.stringify({access_token:'browser-test-supabase-access-token',refresh_token:'browser-test-refresh-token',expires_in:3600,token_type:'bearer',user:{id:'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa',email:identity.email,aud:'authenticated',app_metadata:{provider:'google'},user_metadata:{},created_at:'2026-01-01T00:00:00Z'}})});
    } else if(url.pathname.endsWith('/logout')){
      await route.fulfill({status:204,headers:{'access-control-allow-origin':'*'}});
    } else { await route.fulfill({status:404,headers:{'access-control-allow-origin':'*'},body:'{}'}); }
  });
  await page.goto('/');
  await page.getByLabel('Email').fill(identity.email);
  await page.getByLabel('Password').fill('Browser test password 123!');
  await page.getByRole('button',{name:'Sign in',exact:true}).click();
  await expect(page.getByRole('button',{name:'browser test'})).toBeVisible();
  const linkResponse=page.waitForResponse(response=>response.url().endsWith('/api/auth/supabase/link') && response.request().method()==='POST');
  await page.getByRole('button',{name:'Connect Google account'}).click();
  expect((await linkResponse).status()).toBe(200);
  await expect(page.getByRole('button',{name:'browser test'})).toBeVisible({timeout:30_000});
  await page.getByRole('button',{name:'Sign out'}).click();
  const signInResponse=page.waitForResponse(response=>response.url().endsWith('/api/auth/supabase') && response.request().method()==='POST');
  await page.getByRole('button',{name:'Continue with Google'}).click();
  expect((await signInResponse).status()).toBe(200);
  await expect(page.getByRole('button',{name:'browser test'})).toBeVisible({timeout:30_000});
});
