import { describe, expect, it } from 'vitest';
import { passwordProblem } from './validation';

describe('passwordProblem', () => {
  it('rejects 7 characters and accepts 8', () => {
    expect(passwordProblem('a'.repeat(7))).toMatch(/at least 8/);
    expect(passwordProblem('a'.repeat(8))).toBeNull();
  });
});
