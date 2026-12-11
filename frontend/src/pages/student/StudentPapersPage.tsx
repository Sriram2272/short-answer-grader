import { useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../../api/client';
import type { PaperSummary } from '../../api/types';
import { SubjectTabs } from '../../components/SubjectSelect';
import { Card, ErrorAlert, PageHeader, Spinner, formatScore } from '../../components/ui';
import { useAsync } from '../../lib/useAsync';

/** Published papers, grouped by subject. */
export function StudentPapersPage() {
  const { data, error, loading } = useAsync(() => api.listPapers(), []);
  const [subject, setSubject] = useState<number | null>(null);

  const groups = new Map<string, PaperSummary[]>();
  for (const p of data ?? []) {
    if (subject !== null && p.subject?.id !== subject) continue;
    const key = p.subject ? `${p.subject.code} · ${p.subject.name}` : 'Other';
    groups.set(key, [...(groups.get(key) ?? []), p]);
  }

  return (
    <>
      <PageHeader title="Question papers" />
      <SubjectTabs items={(data ?? []).map((p) => p.subject)} value={subject} onChange={setSubject} />
      <ErrorAlert message={error} />
      {loading && <Spinner label="Loading papers" />}
      {data && data.length === 0 && (
        <Card>
          <p className="text-sm text-slate-700">No question papers are published yet.</p>
        </Card>
      )}
      {[...groups.entries()].sort().map(([name, papers]) => (
        <section key={name} className="mb-6">
          <h2 className="mb-2 text-sm font-semibold uppercase tracking-wide text-slate-500">{name}</h2>
          <ul className="grid gap-3 md:grid-cols-2">
            {papers.map((p) => (
              <li key={p.id}>
                <Link to={`/student/papers/${p.id}`} className="block h-full rounded-lg border border-slate-200 bg-white p-4 shadow-sm hover:border-indigo-400">
                  <h3 className="font-semibold text-indigo-900">{p.title}</h3>
                  <p className="mt-2 text-xs text-slate-600">
                    {p.question_count} question{p.question_count === 1 ? '' : 's'} · {formatScore(p.total_marks)} marks
                  </p>
                </Link>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </>
  );
}
