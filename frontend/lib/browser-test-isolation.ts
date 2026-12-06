type Identity = { kind: string; instance_id: string; workspace_id: string; email: string };
type Response = { ok(): boolean; json(): Promise<unknown> };
type Request = { get(url: string): Promise<Response> };

export async function requireIsolatedBackend(request: Request): Promise<Identity> {
  const [direct, proxied] = await Promise.all([
    request.get('http://127.0.0.1:8001/__browser_test_identity'),
    request.get('http://localhost:3101/api/__browser_test_identity'),
  ]);
  if (!direct.ok() || !proxied.ok()) throw new Error('Browser tests require the isolated test server through the test frontend.');
  const a = await direct.json() as Identity;
  const b = await proxied.json() as Identity;
  const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;
  if (a.kind !== 'knowsphere-isolated-browser-test' || b.kind !== a.kind ||
      !uuid.test(a.instance_id || '') || !uuid.test(a.workspace_id || '') ||
      b.instance_id !== a.instance_id || b.workspace_id !== a.workspace_id ||
      typeof a.email !== 'string' || !/^browser-[a-f0-9]{32}@example\.com$/.test(a.email) || b.email !== a.email) {
    throw new Error('Browser test frontend is not connected to the expected isolated test workspace.');
  }
  return a;
}
