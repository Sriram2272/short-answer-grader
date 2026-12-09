import { Link } from 'react-router-dom';
import { api } from '../../api/client';
import { Card, ErrorAlert, PageHeader, Spinner, formatDate, formatScore } from '../../components/ui';
import { useAsync } from '../../lib/useAsync';

export function QuestionsPage() {
  const { data, error, loading } = useAsync(() => api.listQuestions(), []);

  return (
    <>
      <PageHeader
        title="Your questions"
        actions={
          <Link
            to="/teacher/questions/new"
            className="rounded-md bg-indigo-700 px-3 py-2 text-sm font-medium text-white hover:bg-indigo-800"
          >
            New question
          </Link>
        }
      />
      <ErrorAlert message={error} />
      {loading && <Spinner label="Loading questions" />}
      {data && data.length === 0 && (
        <Card>
          <p className="text-sm text-slate-700">
            You have no questions yet. Create one to start grading.
          </p>
        </Card>
      )}
      {data && data.length > 0 && (
        <ul className="grid gap-3 md:grid-cols-2">
          {data.map((q) => (
            <li key={q.id}>
              <Link
                to={`/teacher/questions/${q.id}`}
                className="block h-full rounded-lg border border-slate-200 bg-white p-4 shadow-sm hover:border-indigo-400"
              >
                <div className="flex items-start justify-between gap-3">
                  <h2 className="font-semibold text-indigo-900">{q.title}</h2>
                  <span
                    className={`shrink-0 rounded-full px-2 py-0.5 text-xs font-medium ${
                      q.is_published ? 'bg-emerald-100 text-emerald-800' : 'bg-slate-200 text-slate-700'
                    }`}
                  >
                    {q.is_published ? 'Published' : 'Draft'}
                  </span>
                </div>
                <p className="mt-1 line-clamp-2 text-sm text-slate-700">{q.prompt}</p>
                <p className="mt-2 text-xs text-slate-600">
                  {formatScore(q.max_marks)} marks · {q.rubric.length} rubric point
                  {q.rubric.length === 1 ? '' : 's'} · created {formatDate(q.created_at)}
                </p>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
