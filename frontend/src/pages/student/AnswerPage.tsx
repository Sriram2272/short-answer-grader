import { useState } from 'react';
import type { FormEvent } from 'react';
import { Link, useParams } from 'react-router-dom';
import { api, errorMessage } from '../../api/client';
import type { StudentSubmissionOut } from '../../api/types';
import { GradeResult, fromStudentSubmission } from '../../components/GradeResult';
import { Button, Card, ErrorAlert, Field, PageHeader, Spinner, formatScore, inputClass } from '../../components/ui';
import { useAsync } from '../../lib/useAsync';

export function AnswerPage() {
  const id = Number(useParams().id);
  const { data: q, error, loading } = useAsync(() => api.getStudentQuestion(id), [id]);
  const [answer, setAnswer] = useState('');
  const [result, setResult] = useState<StudentSubmissionOut | null>(null);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setSubmitError(null);
    try {
      setResult(await api.submitAnswer(id, answer));
    } catch (err) {
      setSubmitError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  if (loading) return <Spinner label="Loading question" />;
  if (error || !q) return <ErrorAlert message={error ?? 'Question not found'} />;

  return (
    <>
      <PageHeader title={q.title} />
      <div className="space-y-5">
        <Card>
          <p className="whitespace-pre-wrap">{q.prompt}</p>
          <p className="mt-2 text-xs text-slate-600">{formatScore(q.max_marks)} marks</p>
        </Card>
        {result ? (
          <Card className="space-y-4">
            <h2 className="text-lg font-semibold">Your result</h2>
            <div>
              <h3 className="text-sm font-semibold">Your answer</h3>
              <p className="mt-1 whitespace-pre-wrap rounded-md bg-slate-50 p-3 text-sm">{result.answer}</p>
            </div>
            <GradeResult grade={fromStudentSubmission(result)} />
            <div className="flex flex-wrap gap-2">
              <Button
                variant="secondary"
                onClick={() => {
                  setResult(null);
                  setAnswer('');
                }}
              >
                Answer again
              </Button>
              <Link
                to="/student/submissions"
                className="rounded-md px-3 py-2 text-sm font-medium text-indigo-700 hover:bg-indigo-50"
              >
                All my submissions
              </Link>
            </div>
          </Card>
        ) : (
          <Card>
            <form onSubmit={onSubmit} className="space-y-3">
              <Field label="Your answer" htmlFor="answer" hint={`${answer.length} / 5000 characters`}>
                <textarea
                  id="answer"
                  rows={8}
                  maxLength={5000}
                  required
                  className={inputClass}
                  value={answer}
                  onChange={(e) => setAnswer(e.target.value)}
                />
              </Field>
              <ErrorAlert message={submitError} />
              <Button type="submit" disabled={busy || answer.trim() === ''}>
                {busy ? 'Grading…' : 'Submit answer'}
              </Button>
            </form>
          </Card>
        )}
      </div>
    </>
  );
}
