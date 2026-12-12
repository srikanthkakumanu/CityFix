import type { Issue, User } from '../src/types';

/** Fixtures mirror the backend's OpenAPI schema (ui/openapi.json); the score is whatever the API says. */
export function issue(over: Partial<Issue> = {}): Issue {
  return {
    id: '11111111-1111-4111-8111-111111111111',
    issue_type: 'pothole',
    description: 'Deep hole by the bus stop',
    latitude: 40.7128,
    longitude: -74.006,
    address: '12 Elm St',
    status: 'open',
    duplicates: 0,
    reported_at: '2026-12-01T12:00:00Z',
    resolved_at: null,
    priority_score: 5,
    escalated: false,
    reporter_contact: null,
    ...over,
  };
}

export function user(over: Partial<User> = {}): User {
  return {
    id: '22222222-2222-4222-8222-222222222222',
    username: 'alice',
    role: 'resident',
    must_change_password: false,
    ...over,
  };
}
