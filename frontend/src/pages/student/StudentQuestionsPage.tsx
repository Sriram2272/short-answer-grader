import { useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../../api/client';
import { Card, ErrorAlert, PageHeader, Spinner, formatScore } from '../../components/ui';
import { SubjectBadge, SubjectTabs } from '../../components/SubjectSelect';
import { useAsync } from '../../lib/useAsync';

export function StudentQuestionsPage() {
  const { data: all, error, loading } = useAsync(() => api.listPublishedQuestions(), []);
  const [subject, setSubject] = useState<number | null>(null);
  const data = all?.filter((q) => subject === null || q.subject?.id === subject);

  return (
    <>
      <PageHeader title="Questions" />
      <SubjectTabs items={(all ?? []).map((q) => q.subject)} value={subject} onChange={setSubject} />
      <ErrorAlert message={error} />
      {loading && <Spinner label="Loading questions" />}
      {data && data.length === 0 && (
        <Card>
          <p className="text-sm text-slate-700">No questions are published yet.</p>
        </Card>
      )}
      {data && data.length > 0 && (
        <ul className="grid gap-3 md:grid-cols-2">
          {data.map((q) => (
            <li key={q.id}>
              <Link
                to={`/student/questions/${q.id}`}
                className="block h-full rounded-lg border border-slate-200 bg-white p-4 shadow-sm hover:border-indigo-400"
              >
                <h2 className="font-semibold text-indigo-900">{q.title}</h2>
                <SubjectBadge subject={q.subject} />
                <p className="mt-1 line-clamp-3 text-sm text-slate-700">{q.prompt}</p>
                <p className="mt-2 text-xs text-slate-600">{formatScore(q.max_marks)} marks</p>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
