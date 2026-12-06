import test from 'node:test';
import assert from 'node:assert/strict';
import { requireIsolatedBackend } from '../lib/browser-test-isolation.ts';

const identity = { kind: 'knowsphere-isolated-browser-test', instance_id: '11111111-1111-4111-8111-111111111111', workspace_id: '22222222-2222-4222-8222-222222222222', email: 'browser-11111111111141118111111111111111@example.com' };
function mockRequest(direct, proxied) {
  return { get: async url => ({ ok: () => true, json: async () => url.includes(':8001') ? direct : proxied }) };
}
test('accepts only matching test server and workspace identities', async () => {
  await requireIsolatedBackend(mockRequest(identity, identity));
  await assert.rejects(requireIsolatedBackend(mockRequest(identity, { ...identity, workspace_id: '33333333-3333-4333-8333-333333333333' })), /not connected/);
  await assert.rejects(requireIsolatedBackend(mockRequest(identity, { ...identity, kind: 'development' })), /not connected/);
  await assert.rejects(requireIsolatedBackend(mockRequest(identity, {})), /not connected/);
  await assert.rejects(requireIsolatedBackend({ get: async () => ({ ok: () => false }) }), /require the isolated test server/);
});
