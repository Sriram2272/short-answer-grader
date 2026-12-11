import { useState } from 'react';
import type { FormEvent } from 'react';
import { useParams } from 'react-router-dom';
import { api, errorMessage } from '../../api/client';
import type { PaperResultOut } from '../../api/types';
import { SubjectBadge } from '../../components/SubjectSelect';
import { Button, Card, ErrorAlert, PageHeader, Spinner, formatScore, inputClass } from '../../components/ui';
import { useAsync } from '../../lib/useAsync';

function ResultCard({ result }: { result: PaperResultOut }) {
  const waiting = result.pending_review > 0;
  return (
    <Card className="mb-5 border-indigo-300">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-sm font-medium text-slate-600">{waiting ? 'Your marks so far' : 'Your total'}</p>
          <p className="text-4xl font-bold tabular-nums text-indigo-800">
            {formatScore(result.total)} <span className="text-xl text-slate-500">/ {formatScore(result.out_of)}</span>
          </p>
        </div>
        {waiting ? (
          <p className="rounded-md bg-amber-50 px-3 py-2 text-sm text-amber-800">
            {result.pending_review} answer{result.pending_review === 1 ? ' is' : 's are'} waiting for your teacher to
            check. Your total will go up once reviewed.
          </p>
        ) : (
          <p className="text-2xl font-semibold tabular-nums">{result.percentage}%</p>
        )}
      </div>
      <ul className="mt-4 divide-y divide-slate-100 text-sm">
        {result.items.map((i) => (
          <li key={i.question_id} className="py-2">
            <div className="flex justify-between gap-3">
              <span>
                Q{i.number}. {i.prompt}
              </span>
              <span className="shrink-0 font-semibold tabular-nums">
                {i.under_review ? 'In review' : i.score == null ? '–' : `${formatScore(i.score)} / ${formatScore(i.max_marks)}`}
              </span>
            </div>
            {!i.under_review && i.feedback.length > 0 && <p className="mt-1 text-xs text-slate-600">{i.feedback.join(' ')}</p>}
          </li>
        ))}
      </ul>
    </Card>
  );
}

export function TakePaperPage() {
  const id = Number(useParams().id);
  const paper = useAsync(() => api.getStudentPaper(id), [id]);
  const previous = useAsync(() => api.myPaperResult(id), [id]);
  const [answers, setAnswers] = useState<Record<number, string>>({});
  const [result, setResult] = useState<PaperResultOut | null>(null);
  const [retake, setRetake] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  if (paper.error) return <ErrorAlert message={paper.error} />;
  const p = paper.data;
  if (!p || previous.loading) return <Spinner label="Loading paper" />;
  const shown = result ?? (previous.data?.submitted ? previous.data : null);
  const answered = p.questions.filter((q) => (answers[q.id] ?? '').trim()).length;

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (answered < p!.questions.length && !window.confirm(`${p!.questions.length - answered} question(s) are blank. Submit anyway?`)) return;
    setBusy(true);
    setError(null);
    try {
      setResult(await api.submitPaper(id, p!.questions.map((q) => ({ question_id: q.id, answer: answers[q.id] ?? '' }))));
      setRetake(false);
      window.scrollTo({ top: 0, behavior: 'smooth' });
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <PageHeader title={p.title} />
      <div className="mb-4 flex flex-wrap items-center gap-3 text-sm text-slate-600">
        <SubjectBadge subject={p.subject} />
        <span>
          {p.question_count} questions · {formatScore(p.total_marks)} marks
        </span>
      </div>
      {p.instructions && <p className="mb-4 text-sm text-slate-700">{p.instructions}</p>}

      {shown && !retake ? (
        <>
          <ResultCard result={shown} />
          <Button variant="secondary" onClick={() => setRetake(true)}>
            Answer again
          </Button>
        </>
      ) : (
        <form onSubmit={submit} className="space-y-4">
          {p.questions.map((q, i) => (
            <Card key={q.id}>
              <label htmlFor={`a-${q.id}`} className="flex items-start justify-between gap-3 font-medium">
                <span>
                  Q{i + 1}. {q.prompt}
                </span>
                <span className="shrink-0 text-sm font-normal text-slate-600">{formatScore(q.max_marks)} marks</span>
              </label>
              <textarea
                id={`a-${q.id}`}
                rows={4}
                maxLength={5000}
                placeholder="Type your answer"
                className={`${inputClass} mt-2`}
                value={answers[q.id] ?? ''}
                onChange={(e) => setAnswers({ ...answers, [q.id]: e.target.value })}
              />
            </Card>
          ))}
          <ErrorAlert message={error} />
          <div className="flex items-center gap-4">
            <Button type="submit" disabled={busy || answered === 0}>
              {busy ? 'Grading your paper…' : 'Submit paper'}
            </Button>
            <span className="text-sm text-slate-600">
              {answered} of {p.questions.length} answered
            </span>
          </div>
        </form>
      )}
    </>
  );
}
