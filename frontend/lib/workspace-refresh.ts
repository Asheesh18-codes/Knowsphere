export async function loadWorkspace<D, H>(loadDocuments: () => Promise<D>, loadHealth: () => Promise<H>) {
  const [documents, health] = await Promise.allSettled([loadDocuments(), loadHealth()]);
  const failures: string[] = [];
  if (documents.status === 'rejected') failures.push('Document list could not be refreshed; displayed documents may be out of date.');
  if (health.status === 'rejected') failures.push('Index health could not be refreshed.');
  return { documents, health, failures };
}
