import test from 'node:test';
import assert from 'node:assert/strict';
import { loadWorkspace } from '../lib/workspace-refresh.ts';

test('keeps documents when index health fails', async () => {
  const result = await loadWorkspace(async () => ['document.md'], async () => { throw new Error('health unavailable'); });
  assert.deepEqual(result.documents, { status: 'fulfilled', value: ['document.md'] });
  assert.equal(result.health.status, 'rejected');
  assert.deepEqual(result.failures, ['Index health could not be refreshed.']);
});

test('keeps health and reports a stale document list when documents fail', async () => {
  const result = await loadWorkspace(async () => { throw new Error('documents unavailable'); }, async () => ({ healthy: true }));
  assert.equal(result.documents.status, 'rejected');
  assert.deepEqual(result.health, { status: 'fulfilled', value: { healthy: true } });
  assert.match(result.failures[0], /documents may be out of date/i);
});

test('reports both failures and no failures accurately', async () => {
  const fail = async () => { throw new Error('offline'); };
  assert.equal((await loadWorkspace(fail, fail)).failures.length, 2);
  assert.deepEqual((await loadWorkspace(async () => [], async () => ({}))).failures, []);
});
