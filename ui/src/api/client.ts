import type {
  Issue,
  IssueStatus,
  ReportIssueRequest,
  Role,
  SessionInfo,
  UiReport,
  User,
} from '../types';

/** The only module that does HTTP. Tokens live in HttpOnly cookies; the UI never sees them. */

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly detail: string,
    readonly correlationId: string | null = null,
  ) {
    super(detail);
    this.name = 'ApiError';
  }

  get passwordChangeRequired(): boolean {
    return this.status === 403 && this.detail === 'password_change_required';
  }
}

const BASE = import.meta.env.VITE_API_BASE ?? '';
const SAFE = new Set(['GET', 'HEAD', 'OPTIONS']);
const NO_REFRESH = new Set(['/auth/login', '/auth/signup', '/auth/refresh', '/auth/logout']);

function readCookie(name: string): string | null {
  const hit = document.cookie.split('; ').find((c) => c.startsWith(`${name}=`));
  return hit ? decodeURIComponent(hit.slice(name.length + 1)) : null;
}

function describe(body: unknown, status: number): string {
  if (body && typeof body === 'object' && 'detail' in body) {
    const { detail } = body as { detail: unknown };
    if (typeof detail === 'string') return detail;
    if (Array.isArray(detail)) {
      return detail
        .map((d) =>
          d && typeof d === 'object' && 'msg' in d ? String((d as { msg: unknown }).msg) : '',
        )
        .filter(Boolean)
        .join('; ');
    }
  }
  return `request failed (${status})`;
}

let refreshing: Promise<boolean> | null = null;

async function refreshSession(): Promise<boolean> {
  refreshing ??= send('POST', '/auth/refresh')
    .then(() => true)
    .catch(() => false)
    .finally(() => {
      refreshing = null;
    });
  return refreshing;
}

async function send(method: string, path: string, body?: unknown): Promise<Response> {
  const headers: Record<string, string> = { 'X-Correlation-ID': crypto.randomUUID() };
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  if (!SAFE.has(method)) {
    const csrf = readCookie('csrf_token');
    if (csrf) headers['X-CSRF-Token'] = csrf;
  }
  const response = await fetch(`${BASE}${path}`, {
    method,
    headers,
    credentials: 'include',
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!response.ok) {
    let parsed: unknown = null;
    try {
      parsed = await response.json();
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(
      response.status,
      describe(parsed, response.status),
      response.headers.get('X-Correlation-ID'),
    );
  }
  return response;
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  try {
    const response = await send(method, path, body);
    return (response.status === 204 ? undefined : await response.json()) as T;
  } catch (error) {
    // An expired access token: try the refresh cookie once, then repeat the request once.
    if (error instanceof ApiError && error.status === 401 && !NO_REFRESH.has(path)) {
      if (await refreshSession()) {
        const response = await send(method, path, body);
        return (response.status === 204 ? undefined : await response.json()) as T;
      }
    }
    throw error;
  }
}

export const api = {
  signup: (username: string, password: string) =>
    request<User>('POST', '/auth/signup', { username, password }),
  login: (username: string, password: string) =>
    request<SessionInfo>('POST', '/auth/login', { username, password }),
  logout: () => request<void>('POST', '/auth/logout'),
  me: () => request<User>('GET', '/auth/me'),
  changePassword: (current_password: string, new_password: string) =>
    request<SessionInfo>('POST', '/auth/change-password', { current_password, new_password }),

  issues: () => request<Issue[]>('GET', '/issues'),
  emergencyQueue: () => request<Issue[]>('GET', '/issues/emergency-queue'),
  report: (body: ReportIssueRequest) => request<Issue>('POST', '/issues', body),
  addDuplicate: (id: string) => request<Issue>('POST', `/issues/${id}/duplicates`),
  setStatus: (id: string, status: IssueStatus) =>
    request<Issue>('PUT', `/issues/${id}/status`, { status }),

  users: () => request<User[]>('GET', '/admin/users'),
  createUser: (username: string, password: string, role: Role) =>
    request<User>('POST', '/admin/users', { username, password, role }),
  assignRole: (id: string, role: Role) => request<User>('PUT', `/admin/users/${id}/role`, { role }),
  resetPassword: (id: string) => request<void>('POST', `/admin/users/${id}/reset-password`),

  reportUi: (report: UiReport) => request<void>('POST', '/telemetry/ui', report),
};
