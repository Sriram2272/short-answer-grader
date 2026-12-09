import { useMemo, useState } from 'react';
import type { FormEvent } from 'react';
import { api, errorMessage } from '../../api/client';
import type { SubmissionOut } from '../../api/types';
import { GradeResult, fromSubmission } from '../../components/GradeResult';
import { Button, Card, ErrorAlert, Field, Notice, PageHeader, Spinner, formatDate, formatScore, inputClass } from '../../components/ui';
import { useAsync } from '../../lib/useAsync';

function ReviewCard({
  sub,
  questionTitle,
  onDone,
}: {
  sub: SubmissionOut;
  questionTitle: string;
  onDone(id: number, message: string): void;
}) {
  const [score, setScore] = useState(sub.auto_score == null ? '' : String(sub.auto_score));
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const formId = `override-${sub.id}`;

  async function run(action: () => Promise<SubmissionOut>, message: string) {
    setBusy(true);
    setError(null);
    try {
      await action();
      onDone(sub.id, message);
    } catch (e) {
      setError(errorMessage(e));
      setBusy(false);
    }
  }

  function onOverride(e: FormEvent) {
    e.preventDefault();
    const finalScore = Number(score);
    void run(
      () => api.overrideSubmission(sub.id, { final_score: finalScore, reason: reason.trim() }),
      `Submission #${sub.id} overridden to ${formatScore(finalScore)}.`,
    );
  }

  return (
    <Card className="space-y-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="font-semibold">
          #{sub.id} · {questionTitle}
        </h2>
        <p className="text-xs text-slate-600">
          {sub.student_ref ? `Student ${sub.student_ref} · ` : sub.student_id != null ? `Student #${sub.student_id} · ` : ''}
          {formatDate(sub.created_at)}
        </p>
      </div>
      <div>
        <h3 className="text-sm font-semibold">Answer</h3>
        <blockquote className="mt-1 whitespace-pre-wrap rounded-md border-l-4 border-slate-300 bg-slate-50 p-3 text-sm">
          {sub.answer || <em className="text-slate-600">(empty answer)</em>}
        </blockquote>
      </div>
      <GradeResult grade={fromSubmission(sub)} />
      <div className="border-t border-slate-200 pt-4">
        <ErrorAlert message={error} />
        <div className="mt-2 flex flex-col gap-4 md:flex-row md:items-end">
          <Button
            variant="secondary"
            disabled={busy || sub.auto_score == null}
            onClick={() => void run(() => api.acceptSubmission(sub.id), `Submission #${sub.id} accepted.`)}
          >
            Accept auto score
          </Button>
          <form id={formId} onSubmit={onOverride} className="flex flex-1 flex-col gap-3 sm:flex-row sm:items-end">
            <div className="sm:w-32">
              <Field label={`Score (max ${formatScore(sub.max_marks)})`} htmlFor={`${formId}-score`}>
                <input
                  id={`${formId}-score`}
                  type="number"
                  min={0}
                  max={sub.max_marks}
                  step="any"
                  required
                  className={inputClass}
                  value={score}
                  onChange={(e) => setScore(e.target.value)}
                />
              </Field>
            </div>
            <div className="flex-1">
              <Field label="Reason" htmlFor={`${formId}-reason`}>
                <input
                  id={`${formId}-reason`}
                  required
                  minLength={3}
                  maxLength={1000}
                  className={inputClass}
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                />
              </Field>
            </div>
            <Button type="submit" disabled={busy}>
              Override
            </Button>
          </form>
        </div>
      </div>
    </Card>
  );
}

export function ReviewQueuePage() {
  const [questionId, setQuestionId] = useState<number | undefined>(undefined);
  const questions = useAsync(() => api.listQuestions(), []);
  const queue = useAsync(() => api.listSubmissions({ needs_review: true, question_id: questionId }), [questionId]);
  const [notice, setNotice] = useState<string | null>(null);

  const titles = useMemo(
    () => new Map((questions.data ?? []).map((q) => [q.id, q.title])),
    [questions.data],
  );

  function onDone(id: number, message: string) {
    queue.setData((prev) => prev?.filter((s) => s.id !== id));
    setNotice(message);
  }

  return (
    <>
      <PageHeader
        title="Review queue"
        actions={
          <div className="flex items-end gap-2">
            <div>
              <label htmlFor="queue-question" className="block text-xs font-medium text-slate-700">
                Question
              </label>
              <select
                id="queue-question"
                className={inputClass}
                value={questionId ?? ''}
                onChange={(e) => setQuestionId(e.target.value ? Number(e.target.value) : undefined)}
              >
                <option value="">All questions</option>
                {(questions.data ?? []).map((q) => (
                  <option key={q.id} value={q.id}>
                    {q.title}
                  </option>
                ))}
              </select>
            </div>
            <Button variant="secondary" onClick={queue.reload}>
              Refresh
            </Button>
          </div>
        }
      />
      <div className="space-y-4">
        {notice && <Notice>{notice}</Notice>}
        <ErrorAlert message={queue.error} />
        {queue.loading && <Spinner label="Loading flagged submissions" />}
        {!queue.loading && queue.data?.length === 0 && (
          <Card>
            <p className="text-sm text-slate-700">Nothing to review. Every graded answer is confirmed.</p>
          </Card>
        )}
        {!queue.loading &&
          queue.data?.map((s) => (
            <ReviewCard
              key={s.id}
              sub={s}
              questionTitle={titles.get(s.question_id) ?? `Question #${s.question_id}`}
              onDone={onDone}
            />
          ))}
      </div>
    </>
  );
}
