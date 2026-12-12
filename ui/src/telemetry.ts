import { api } from './api/client';

/**
 * Front-end error and performance reporting. Reports carry a short name and a number only:
 * no messages, URLs, stack traces or identifiers, so no personal data can leave the browser.
 */

const NAME_OK = /^[A-Za-z0-9_.-]{1,40}$/;

export function safeName(raw: string): string {
  const cleaned = raw.replace(/[^A-Za-z0-9_.-]/g, '_').slice(0, 40);
  return NAME_OK.test(cleaned) ? cleaned : 'unknown';
}

export function reportError(error: unknown): void {
  const name = error instanceof Error ? safeName(error.name) : 'unknown';
  void api.reportUi({ kind: 'error', name }).catch(() => undefined);
}

export function reportVital(name: string, value: number): void {
  void api.reportUi({ kind: 'web_vital', name: safeName(name), value }).catch(() => undefined);
}

export function installGlobalReporting(): void {
  window.addEventListener('error', (event) => reportError(event.error));
  window.addEventListener('unhandledrejection', (event) => reportError(event.reason));
  if (typeof PerformanceObserver === 'undefined') return;
  try {
    new PerformanceObserver((list) => {
      const last = list.getEntries().at(-1);
      if (last) reportVital('LCP', Math.round(last.startTime));
    }).observe({ type: 'largest-contentful-paint', buffered: true });
  } catch {
    /* the browser does not support this measure */
  }
}
