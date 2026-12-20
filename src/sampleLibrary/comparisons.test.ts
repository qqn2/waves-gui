import { it, expect } from 'vitest';
import { comparisons } from './comparisons';
import { SAMPLE_LEARNING_NOTES } from './learningNotes';

it('pairs two distinct live lessons once, with a specific comparison to make', () => {
  expect(comparisons.length).toBeGreaterThanOrEqual(60);
  expect(new Set(comparisons.map(({ a, b }) => [a, b].sort().join(':'))).size).toBe(comparisons.length);
  for (const { a, b, question, insight } of comparisons) {
    expect(a).not.toEqual(b);
    expect(SAMPLE_LEARNING_NOTES[a]?.stages.length, a).toBeGreaterThan(0);
    expect(SAMPLE_LEARNING_NOTES[b]?.stages.length, b).toBeGreaterThan(0);
    expect(question).toMatch(/\?$/);
    expect(insight.length).toBeGreaterThan(50);
  }
});
