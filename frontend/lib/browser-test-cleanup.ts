import type { APIRequestContext } from '@playwright/test';
import { requireIsolatedBackend } from './browser-test-isolation';

/** Delete only the named test document, using the owner of the verified test workspace. */
export async function cleanupBrowserDocument(request: APIRequestContext, filename: string): Promise<void> {
  // Check both direct and proxied identities again before any mutation.
  const identity = await requireIsolatedBackend(request);
  const origin = 'http://localhost:3101';
  const login = await request.post('http://127.0.0.1:8001/auth/login', {
    headers: { Origin: origin },
    data: { email: identity.email, password: 'Browser test password 123!' },
  });
  if (!login.ok()) throw new Error(`Test cleanup sign-in failed (${login.status()}).`);
  const { csrf_token: csrf } = await login.json();
  if (typeof csrf !== 'string' || !csrf) throw new Error('Test cleanup did not receive a CSRF token.');
  const result = await request.delete(`http://127.0.0.1:8001/documents/${encodeURIComponent(filename)}`, {
    headers: { Origin: origin, 'X-CSRF-Token': csrf, 'X-Workspace-ID': identity.workspace_id },
  });
  if (!result.ok() && result.status() !== 404) {
    throw new Error(`Test document cleanup failed (${result.status()}).`);
  }
}
