import { PREVIEW_PLANS, PREVIEW_UNAVAILABLE_MESSAGE, STATIC_PREVIEW } from './preview.ts';

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  if (STATIC_PREVIEW) {
    if (path === '/plans') return PREVIEW_PLANS as unknown as T;
    throw new ApiError(503, PREVIEW_UNAVAILABLE_MESSAGE);
  }

  const res = await fetch(path, {
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers ?? {}),
    },
    ...init,
  });

  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const body = (await res.json()) as { detail?: string };
      if (body.detail) message = body.detail;
    } catch {
      // ignore non-JSON error body
    }
    throw new ApiError(res.status, message);
  }

  return (await res.json()) as T;
}
