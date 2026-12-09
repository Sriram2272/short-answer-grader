import { useMemo } from 'react';
import { api } from '../../api/client';
import { GradeResult, fromStudentSubmission } from '../../components/GradeResult';
import { Card, ErrorAlert, PageHeader, Spinner, formatDate, formatScore } from '../../components/ui';
import { useAsync } from '../../lib/useAsync';

export function MySubmissionsPage() {
  const subs = useAsync(() => api.mySubmissions(), []);
  const questions = useAsync(() => api.listPublishedQuestions(), []);
  const titles = useMemo(
    () => new Map((questions.data ?? []).map((q) => [q.id, q.title])),
    [questions.data],
  );

  return (
    <>
      <PageHeader title="My submissions" />
      <ErrorAlert message={subs.error} />
      {subs.loading && <Spinner label="Loading submissions" />}
      {subs.data && subs.data.length === 0 && (
        <Card>
          <p className="text-sm text-slate-700">You have not submitted any answers yet.</p>
        </Card>
      )}
      {subs.data && subs.data.length > 0 && (
        <ul className="space-y-3">
          {subs.data.map((s) => (
            <li key={s.id}>
              <details className="group rounded-lg border border-slate-200 bg-white shadow-sm">
                <summary className="flex cursor-pointer flex-wrap items-center justify-between gap-2 p-4">
                  <span>
                    <span className="font-medium">{titles.get(s.question_id) ?? `Question #${s.question_id}`}</span>
                    <span className="block text-xs text-slate-600">{formatDate(s.created_at)}</span>
                  </span>
                  {s.under_review || s.score == null ? (
                    <span className="rounded-full bg-amber-100 px-2.5 py-0.5 text-xs font-medium text-amber-900">
                      Under review
                    </span>
                  ) : (
                    <span className="font-semibold tabular-nums">
                      {formatScore(s.score)} / {formatScore(s.max_marks)}
                    </span>
                  )}
                </summary>
                <div className="space-y-4 border-t border-slate-200 p-4">
                  <div>
                    <h3 className="text-sm font-semibold">Your answer</h3>
                    <p className="mt-1 whitespace-pre-wrap rounded-md bg-slate-50 p-3 text-sm">{s.answer}</p>
                  </div>
                  <GradeResult grade={fromStudentSubmission(s)} />
                </div>
              </details>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
