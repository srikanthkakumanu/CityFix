import { describe, expect, it } from 'vitest';
import { formatCoordinates, formatDate, formatScore, issueTypeLabel, statusLabel } from './format';

describe('format', () => {
  it('shows the score exactly as given, to one decimal', () => {
    expect(formatScore(15)).toBe('15.0');
    expect(formatScore(-8)).toBe('-8.0');
    expect(formatScore(14.04)).toBe('14.0');
  });

  it('labels issue types and statuses', () => {
    expect(issueTypeLabel('water_main_leak')).toBe('Water main leak');
    expect(statusLabel('in_progress')).toBe('In progress');
  });

  it('formats coordinates and tolerates a bad date', () => {
    expect(formatCoordinates(40.71283, -74.00601)).toBe('40.71283, -74.00601');
    expect(formatDate('not a date')).toBe('not a date');
    expect(formatDate('2026-12-01T12:00:00Z')).not.toBe('2026-12-01T12:00:00Z');
  });
});
