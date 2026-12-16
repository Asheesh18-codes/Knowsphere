export type Identity = {
  id: string;
  email: string;
  csrf_token: string;
};

export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
  ) {
    super(message);
  }
}

export async function api<T>(
  path: string,
  options: RequestInit = {},
  identity?: Identity | null,
  workspaceId?: string,
): Promise<T> {
  const headers = new Headers(options.headers);

  if (identity) {
    headers.set("X-CSRF-Token", identity.csrf_token);
  }
  if (workspaceId) {
    headers.set("X-Workspace-ID", workspaceId);
  }

  const response = await fetch(`/api${path}`, {
    ...options,
    headers,
    credentials: "same-origin",
    cache: "no-store",
  });

  const data = await response.json().catch(() => ({}));

  if (!response.ok) {
    throw new ApiError(
      typeof data.detail === "string"
        ? data.detail
        : `Request failed (${response.status}).`,
      response.status,
    );
  }

  return data as T;
}