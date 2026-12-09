import { describe, expect, it } from 'vitest';
import { checkRubric, parseKeywords, rowsToPoints } from './rubric';
import type { RubricRow } from './rubric';

const row = (marks: string, text = 'point', keywords = ''): RubricRow => ({ key: marks + text, text, marks, keywords });

describe('rubric helpers', () => {
  it('accepts an empty rubric', () => {
    expect(checkRubric([], 5).ok).toBe(true);
  });

  it('accepts marks that add up to max marks, despite float noise', () => {
    const check = checkRubric([row('0.1'), row('0.2')], 0.3);
    expect(check).toMatchObject({ ok: true, total: 0.3 });
  });

  it('rejects a total that does not match max marks', () => {
    const check = checkRubric([row('2'), row('2')], 5);
    expect(check.ok).toBe(false);
    expect(check.total).toBe(4);
    expect(check.message).toContain('does not match');
  });

  it('rejects non-positive marks and empty text', () => {
    expect(checkRubric([row('0'), row('5')], 5).ok).toBe(false);
    expect(checkRubric([row('5', '  ')], 5).ok).toBe(false);
  });

  it('splits comma-separated keywords', () => {
    expect(parseKeywords(' photosynthesis, , chlorophyll ,light ')).toEqual(['photosynthesis', 'chlorophyll', 'light']);
    expect(rowsToPoints([row('2', ' Uses light ', 'sun, energy')])).toEqual([
      { text: 'Uses light', marks: 2, keywords: ['sun', 'energy'] },
    ]);
  });
});
