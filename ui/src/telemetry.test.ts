import { afterEach, describe, expect, it, vi } from 'vitest';
import { reportError, reportVital, safeName } from './telemetry';

describe('telemetry', () => {
  afterEach(() => vi.unstubAllGlobals());

  it('turns anything into a short safe name', () => {
    expect(safeName('TypeError')).toBe('TypeError');
    expect(safeName('user alice@example.com failed')).toBe('user_alice_example.com_failed');
    expect(safeName('x'.repeat(100))).toHaveLength(40);
    expect(safeName('')).toBe('unknown');
  });

  it('reports an error by name only, never its message or stack', () => {
    const fetchMock = vi.fn(() => Promise.resolve(new Response(null, { status: 202 })));
    vi.stubGlobal('fetch', fetchMock);
    reportError(new TypeError('alice@example.com could not be saved'));
    const [, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(JSON.parse(init.body as string)).toEqual({ kind: 'error', name: 'TypeError' });
    expect(init.body).not.toContain('alice');
  });

  it('reports a web vital as a name and a number', () => {
    const fetchMock = vi.fn(() => Promise.resolve(new Response(null, { status: 202 })));
    vi.stubGlobal('fetch', fetchMock);
    reportVital('LCP', 1800);
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe('/telemetry/ui');
    expect(JSON.parse(init.body as string)).toEqual({
      kind: 'web_vital',
      name: 'LCP',
      value: 1800,
    });
  });

  it('never throws when reporting itself fails', () => {
    vi.stubGlobal('fetch', () => Promise.reject(new Error('offline')));
    expect(() => reportError(new Error('x'))).not.toThrow();
  });
});
