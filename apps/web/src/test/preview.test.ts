import { afterEach, describe, expect, it, vi } from 'vitest';

afterEach(() => {
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
  vi.resetModules();
});

describe('static preview mode', () => {
  it('serves the bundled plans and refuses every other API call', async () => {
    vi.stubEnv('VITE_STATIC_PREVIEW', 'true');
    vi.resetModules();
    const fetchSpy = vi.fn();
    vi.stubGlobal('fetch', fetchSpy);

    const { apiFetch, ApiError } = await import('../lib/api.ts');

    const plans = await apiFetch<{ id: string }[]>('/plans');
    expect(plans.map((p) => p.id)).toEqual(['free', 'pro', 'enterprise']);

    await expect(apiFetch('/me')).rejects.toBeInstanceOf(ApiError);
    await expect(apiFetch('/demo/start', { method: 'POST' })).rejects.toMatchObject({ status: 503 });
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  it('calls the network normally when preview mode is off', async () => {
    vi.stubEnv('VITE_STATIC_PREVIEW', '');
    vi.resetModules();
    const fetchSpy = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ status: 'ok' }), { status: 200 }),
    );
    vi.stubGlobal('fetch', fetchSpy);

    const { apiFetch } = await import('../lib/api.ts');
    await expect(apiFetch('/healthz')).resolves.toEqual({ status: 'ok' });
    expect(fetchSpy).toHaveBeenCalledTimes(1);
  });
});
