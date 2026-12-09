import { useState } from 'react';
import type { FormEvent } from 'react';
import { api, errorMessage } from '../api/client';
import type { GradeOut, QuestionOut } from '../api/types';
import { GradeResult, fromGrade } from './GradeResult';
import { Button, ErrorAlert, Field, inputClass } from './ui';

/** Grade a trial answer against a question's current reference answer and rubric (nothing is stored). */
export function Sandbox({ question }: { question: QuestionOut }) {
  const [answer, setAnswer] = useState('');
  const [result, setResult] = useState<GradeOut | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const g = await api.grade({
        question: question.prompt,
        reference_answer: question.reference_answer,
        answer,
        max_marks: question.max_marks,
        rubric: question.rubric.map((p) => ({ text: p.text, marks: p.marks, keywords: p.keywords })),
      });
      setResult(g);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-4">
      <form onSubmit={onSubmit} className="space-y-3">
        <Field label="Trial answer" htmlFor="sandbox-answer" hint="Graded with the saved rubric; not stored.">
          <textarea
            id="sandbox-answer"
            rows={4}
            maxLength={5000}
            className={inputClass}
            value={answer}
            onChange={(e) => setAnswer(e.target.value)}
          />
        </Field>
        <Button type="submit" disabled={busy || answer.trim() === ''}>
          {busy ? 'Grading…' : 'Grade answer'}
        </Button>
      </form>
      <ErrorAlert message={error} />
      {result && (
        <div className="border-t border-slate-200 pt-4">
          <GradeResult grade={fromGrade(result)} />
        </div>
      )}
    </div>
  );
}
