import { checkRubric, emptyRow } from '../lib/rubric';
import type { RubricRow } from '../lib/rubric';
import { Button, inputClass } from './ui';

const MAX_POINTS = 20; // QuestionCreate.rubric maxItems

interface Props {
  rows: RubricRow[];
  maxMarks: number;
  onChange(rows: RubricRow[]): void;
}

/** Dynamic list of rubric points with a live "total vs max marks" check. */
export function RubricEditor({ rows, maxMarks, onChange }: Props) {
  const check = checkRubric(rows, maxMarks);

  function update(key: string, patch: Partial<RubricRow>) {
    onChange(rows.map((r) => (r.key === key ? { ...r, ...patch } : r)));
  }

  return (
    <fieldset className="space-y-3">
      <legend className="text-sm font-medium text-slate-700">Rubric</legend>
      {rows.length === 0 && (
        <p className="text-sm text-slate-600">No rubric points. Add some to grade per point.</p>
      )}
      <ol className="space-y-3">
        {rows.map((row, i) => (
          <li key={row.key} className="rounded-md border border-slate-200 bg-slate-50 p-3">
            <div className="grid gap-3 sm:grid-cols-[1fr_7rem]">
              <div className="space-y-1">
                <label htmlFor={`${row.key}-text`} className="text-xs font-medium text-slate-700">
                  Point {i + 1}
                </label>
                <textarea
                  id={`${row.key}-text`}
                  rows={2}
                  className={inputClass}
                  value={row.text}
                  onChange={(e) => update(row.key, { text: e.target.value })}
                  required
                />
              </div>
              <div className="space-y-1">
                <label htmlFor={`${row.key}-marks`} className="text-xs font-medium text-slate-700">
                  Marks
                </label>
                <input
                  id={`${row.key}-marks`}
                  type="number"
                  min={0}
                  step="any"
                  className={inputClass}
                  value={row.marks}
                  onChange={(e) => update(row.key, { marks: e.target.value })}
                  required
                />
              </div>
            </div>
            <div className="mt-2 flex flex-col gap-2 sm:flex-row sm:items-end">
              <div className="flex-1 space-y-1">
                <label htmlFor={`${row.key}-kw`} className="text-xs font-medium text-slate-700">
                  Keywords (comma-separated)
                </label>
                <input
                  id={`${row.key}-kw`}
                  className={inputClass}
                  value={row.keywords}
                  onChange={(e) => update(row.key, { keywords: e.target.value })}
                />
              </div>
              <Button
                variant="ghost"
                onClick={() => onChange(rows.filter((r) => r.key !== row.key))}
                aria-label={`Remove point ${i + 1}`}
              >
                Remove
              </Button>
            </div>
          </li>
        ))}
      </ol>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Button
          variant="secondary"
          onClick={() => onChange([...rows, emptyRow()])}
          disabled={rows.length >= MAX_POINTS}
        >
          Add point
        </Button>
        <p
          data-testid="rubric-check"
          aria-live="polite"
          className={`text-sm font-medium ${check.ok ? 'text-emerald-700' : 'text-red-700'}`}
        >
          {check.message}
        </p>
      </div>
    </fieldset>
  );
}
