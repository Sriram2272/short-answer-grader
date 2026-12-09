import type { RubricPointIn, RubricPointOut } from '../api/types';

/** Editable form state for one rubric point (marks and keywords kept as raw input strings). */
export interface RubricRow {
  key: string;
  text: string;
  marks: string;
  keywords: string;
}

let nextKey = 0;
export function newRowKey(): string {
  nextKey += 1;
  return `row-${nextKey}`;
}

export function emptyRow(): RubricRow {
  return { key: newRowKey(), text: '', marks: '1', keywords: '' };
}

export function rowsFromPoints(points: (RubricPointIn | RubricPointOut)[]): RubricRow[] {
  return points.map((p) => ({
    key: newRowKey(),
    text: p.text,
    marks: String(p.marks),
    keywords: (p.keywords ?? []).join(', '),
  }));
}

export function parseKeywords(raw: string): string[] {
  return raw
    .split(',')
    .map((k) => k.trim())
    .filter((k) => k.length > 0);
}

export function rowsToPoints(rows: RubricRow[]): RubricPointIn[] {
  return rows.map((r) => ({
    text: r.text.trim(),
    marks: Number(r.marks),
    keywords: parseKeywords(r.keywords),
  }));
}

/** Round to avoid float noise such as 0.1 + 0.2. */
function round(n: number): number {
  return Math.round(n * 1000) / 1000;
}

export function rubricTotal(rows: RubricRow[]): number {
  return round(rows.reduce((sum, r) => sum + (Number.isFinite(Number(r.marks)) ? Number(r.marks) : 0), 0));
}

export interface RubricCheck {
  total: number;
  ok: boolean;
  message: string;
}

/**
 * The backend requires rubric marks to add up to max_marks, or the rubric to be empty.
 * Returns whether the current rows satisfy that, with a human-readable message.
 */
export function checkRubric(rows: RubricRow[], maxMarks: number): RubricCheck {
  const total = rubricTotal(rows);
  if (rows.length === 0) {
    return { total, ok: true, message: 'No rubric: grading uses the reference answer only.' };
  }
  const bad = rows.find((r) => !(Number(r.marks) > 0));
  if (bad) return { total, ok: false, message: 'Every rubric point needs marks greater than 0.' };
  const empty = rows.find((r) => r.text.trim() === '');
  if (empty) return { total, ok: false, message: 'Every rubric point needs a description.' };
  if (!(maxMarks > 0)) return { total, ok: false, message: 'Max marks must be greater than 0.' };
  if (Math.abs(total - maxMarks) > 1e-6) {
    return {
      total,
      ok: false,
      message: `Rubric total ${total} does not match max marks ${maxMarks}.`,
    };
  }
  return { total, ok: true, message: `Rubric total ${total} matches max marks.` };
}
