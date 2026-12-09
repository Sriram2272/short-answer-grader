import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { api, errorMessage } from '../../api/client';
import { BatchUpload } from '../../components/BatchUpload';
import { Sandbox } from '../../components/Sandbox';
import { Button, Card, ErrorAlert, PageHeader, Spinner, formatScore } from '../../components/ui';
import { useAsync } from '../../lib/useAsync';

export function QuestionDetailPage() {
  const id = Number(useParams().id);
  const navigate = useNavigate();
  const { data: q, error, loading } = useAsync(() => api.getQuestion(id), [id]);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [deleting, setDeleting] = useState(false);

  async function onDelete() {
    if (!window.confirm('Delete this question and all its submissions? This cannot be undone.')) return;
    setDeleting(true);
    setDeleteError(null);
    try {
      await api.deleteQuestion(id);
      navigate('/teacher/questions');
    } catch (e) {
      setDeleteError(errorMessage(e));
      setDeleting(false);
    }
  }

  if (loading) return <Spinner label="Loading question" />;
  if (error || !q) return <ErrorAlert message={error ?? 'Question not found'} />;

  return (
    <>
      <PageHeader
        title={q.title}
        actions={
          <>
            <Link
              to={`/teacher/questions/${q.id}/edit`}
              className="rounded-md border border-slate-300 bg-white px-3 py-2 text-sm font-medium hover:bg-slate-100"
            >
              Edit
            </Link>
            <Link
              to={`/teacher/analytics?question_id=${q.id}`}
              className="rounded-md border border-slate-300 bg-white px-3 py-2 text-sm font-medium hover:bg-slate-100"
            >
              Analytics
            </Link>
            <Button variant="danger" onClick={onDelete} disabled={deleting}>
              {deleting ? 'Deleting…' : 'Delete'}
            </Button>
          </>
        }
      />
      <ErrorAlert message={deleteError} />
      <div className="grid gap-5 lg:grid-cols-2">
        <Card className="space-y-3">
          <h2 className="text-lg font-semibold">Question</h2>
          <p className="whitespace-pre-wrap text-sm">{q.prompt}</p>
          <h3 className="text-sm font-semibold">Reference answer</h3>
          <p className="whitespace-pre-wrap text-sm text-slate-700">{q.reference_answer}</p>
          <p className="text-xs text-slate-600">
            {formatScore(q.max_marks)} marks · {q.is_published ? 'published' : 'not published'}
            {q.use_course_material ? ' · uses course material' : ''}
          </p>
          <h3 className="text-sm font-semibold">Rubric</h3>
          {q.rubric.length === 0 ? (
            <p className="text-sm text-slate-600">No rubric points.</p>
          ) : (
            <ol className="list-decimal space-y-1 pl-5 text-sm">
              {q.rubric.map((p) => (
                <li key={p.id}>
                  {p.text} <span className="text-slate-600">({formatScore(p.marks)})</span>
                  {p.keywords.length > 0 && (
                    <span className="block text-xs text-slate-600">Keywords: {p.keywords.join(', ')}</span>
                  )}
                </li>
              ))}
            </ol>
          )}
        </Card>
        <Card>
          <h2 className="mb-3 text-lg font-semibold">Try an answer</h2>
          <Sandbox question={q} />
        </Card>
      </div>
      <Card className="mt-5">
        <h2 className="mb-3 text-lg font-semibold">Batch grading</h2>
        <BatchUpload questionId={q.id} />
      </Card>
    </>
  );
}
