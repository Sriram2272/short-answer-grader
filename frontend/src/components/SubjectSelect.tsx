import { api } from '../api/client';
import type { SubjectRef } from '../api/types';
import { useAsync } from '../lib/useAsync';
import { Field, inputClass } from './ui';

/** Drop-down of all subjects, for forms. */
export function SubjectSelect({
  value,
  onChange,
  reloadKey = 0,
}: {
  value: string;
  onChange(v: string): void;
  reloadKey?: number;
}) {
  const { data } = useAsync(() => api.listSubjects(), [reloadKey]);
  return (
    <Field label="Subject" htmlFor="subject">
      <select id="subject" className={inputClass} value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="">Not classified</option>
        {(data ?? []).map((s) => (
          <option key={s.id} value={s.id}>
            {s.code} · {s.name}
          </option>
        ))}
      </select>
    </Field>
  );
}

export function SubjectBadge({ subject }: { subject: SubjectRef | null | undefined }) {
  if (!subject) return null;
  return (
    <span
      title={subject.name}
      className="mt-1 inline-block rounded-full bg-violet-100 px-2 py-0.5 text-xs font-semibold text-violet-800"
    >
      {subject.code} · {subject.name}
    </span>
  );
}

/** "All / CSB306 / CSE205" filter built from the subjects present in a list. */
export function SubjectTabs({
  items,
  value,
  onChange,
}: {
  items: (SubjectRef | null | undefined)[];
  value: number | null;
  onChange(v: number | null): void;
}) {
  const subjects = new Map<number, SubjectRef>();
  for (const s of items) if (s) subjects.set(s.id, s);
  if (subjects.size === 0) return null;
  const options: [number | null, string][] = [
    [null, 'All subjects'],
    ...[...subjects.values()]
      .sort((a, b) => a.code.localeCompare(b.code))
      .map((s): [number, string] => [s.id, `${s.code} · ${s.name}`]),
  ];
  return (
    <div className="mb-4 flex flex-wrap gap-2" role="group" aria-label="Filter by subject">
      {options.map(([id, label]) => (
        <button
          key={id ?? 'all'}
          type="button"
          aria-pressed={value === id}
          onClick={() => onChange(id)}
          className={`rounded-full border px-3 py-1 text-sm font-medium ${
            value === id
              ? 'border-indigo-700 bg-indigo-700 text-white'
              : 'border-slate-300 bg-white text-slate-700 hover:bg-slate-100'
          }`}
        >
          {label}
        </button>
      ))}
    </div>
  );
}
