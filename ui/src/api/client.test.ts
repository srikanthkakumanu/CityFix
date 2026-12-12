import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError, api } from './client';

type Call = { url: string; init: RequestInit };

function json(status: number, body: unknown, headers: Record<string, string> = {}): Response {
  return new Response(body === undefined ? null : JSON.stringify(body), { status, headers });
}

describe('api client', () => {
  let calls: Call[];
  let responses: Response[];

  beforeEach(() => {
    calls = [];
    responses = [];
    vi.stubGlobal('fetch', (url: string, init: RequestInit) => {
      calls.push({ url, init });
      const next = responses.shift();
      if (!next) throw new Error('unexpected request');
      return Promise.resolve(next);
    });
    document.cookie = 'csrf_token=abc123';
  });
  afterEach(() => {
    vi.unstubAllGlobals();
    document.cookie = 'csrf_token=; expires=Thu, 01 Jan 1970 00:00:00 GMT';
  });

  const headers = (i: number) => calls[i]?.init.headers as Record<string, string>;

  it('sends cookies, a correlation id, and the CSRF header on writes only', async () => {
    responses.push(json(200, []), json(200, {}));
    await api.issues();
    await api.report({ issue_type: 'pothole', description: 'x', latitude: 1, longitude: 2 });
    expect(calls[0]?.init.credentials).toBe('include');
    expect(headers(0)['X-Correlation-ID']).toMatch(/^[0-9a-f-]{36}$/);
    expect(headers(0)['X-CSRF-Token']).toBeUndefined();
    expect(headers(1)['X-CSRF-Token']).toBe('abc123');
    expect(headers(1)['Content-Type']).toBe('application/json');
  });

  it('never puts tokens or passwords in a URL', async () => {
    responses.push(json(200, { user_id: 'u', role: 'resident', must_change_password: false }));
    await api.login('alice', 'secret-pass-1');
    expect(calls[0]?.url).toBe('/auth/login');
    expect(calls[0]?.url).not.toContain('secret-pass-1');
  });

  it('maps error bodies to ApiError with status, detail and correlation id', async () => {
    responses.push(json(409, { detail: 'conflict' }, { 'X-Correlation-ID': 'cid-1' }));
    const error = await api.signup('a', 'b').catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 409, detail: 'conflict', correlationId: 'cid-1' });
  });

  it('joins validation messages from a 422 and survives a non-JSON error body', async () => {
    responses.push(json(422, { detail: [{ msg: 'too short' }, { msg: 'bad name' }] }));
    await expect(api.signup('a', 'b')).rejects.toMatchObject({ detail: 'too short; bad name' });
    responses.push(new Response('<html>bad gateway</html>', { status: 502 }));
    await expect(api.issues()).rejects.toMatchObject({
      status: 502,
      detail: 'request failed (502)',
    });
  });

  it('recognises the must-change-password refusal', async () => {
    responses.push(json(403, { detail: 'password_change_required' }));
    const error = await api.me().catch((e: unknown) => e);
    expect((error as ApiError).passwordChangeRequired).toBe(true);
  });

  it('refreshes once on 401 and repeats the request', async () => {
    responses.push(
      json(401, { detail: 'not authenticated' }),
      json(200, {}),
      json(200, [{ id: 1 }]),
    );
    expect(await api.issues()).toEqual([{ id: 1 }]);
    expect(calls.map((c) => c.url)).toEqual(['/issues', '/auth/refresh', '/issues']);
  });

  it('gives up when the refresh fails, and does not refresh for login or for 204s', async () => {
    responses.push(json(401, { detail: 'x' }), json(401, { detail: 'x' }));
    await expect(api.issues()).rejects.toMatchObject({ status: 401 });
    responses.push(json(401, { detail: 'invalid' }));
    await expect(api.login('a', 'b')).rejects.toMatchObject({ status: 401 });
    expect(calls.map((c) => c.url)).toEqual(['/issues', '/auth/refresh', '/auth/login']);
    responses.push(new Response(null, { status: 204 }));
    expect(await api.logout()).toBeUndefined();
  });
});
