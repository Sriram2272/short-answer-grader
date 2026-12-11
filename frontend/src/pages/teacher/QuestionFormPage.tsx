import { useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { api, errorMessage } from '../../api/client';
import type { QuestionCreate, RetrievedPassage } from '../../api/types';
import { RubricEditor } from '../../components/RubricEditor';
import { Button, Card, ErrorAlert, Field, Notice, PageHeader, Spinner, inputClass } from '../../components/ui';
import { SubjectSelect } from '../../components/SubjectSelect';
import { checkRubric, rowsFromPoints, rowsToPoints } from '../../lib/rubric';
import type { RubricRow } from '../../lib/rubric';

interface FormState {
  subjectId: string;
  title: string;
  prompt: string;
  referenceAnswer: string;
  maxMarks: string;
  useCourseMaterial: boolean;
  isPublished: boolean;
  rubric: RubricRow[];
}

const EMPTY: FormState = {
  subjectId: '',
  title: '',
  prompt: '',
  referenceAnswer: '',
  maxMarks: '5',
  useCourseMaterial: false,
  isPublished: true,
  rubric: [],
};

interface DraftInfo {
  model: string;
  sources: RetrievedPassage[];
}

/** Create (no :id) or edit (with :id) a question and its rubric. */
export function QuestionFormPage() {
  const { id } = useParams();
  const questionId = id ? Number(id) : null;
  const navigate = useNavigate();
  const [form, setForm] = useState<FormState>(EMPTY);
  const [loading, setLoading] = useState(questionId !== null);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [drafting, setDrafting] = useState(false);
  const [draftError, setDraftError] = useState<string | null>(null);
  const [draftInfo, setDraftInfo] = useState<DraftInfo | null>(null);

  useEffect(() => {
    if (questionId === null) return;
    let cancelled = false;
    api
      .getQuestion(questionId)
      .then((q) => {
        if (cancelled) return;
        setForm({
          subjectId: q.subject_id ? String(q.subject_id) : '',
          title: q.title,
          prompt: q.prompt,
          referenceAnswer: q.reference_answer,
          maxMarks: String(q.max_marks),
          useCourseMaterial: q.use_course_material,
          isPublished: q.is_published,
          rubric: rowsFromPoints(q.rubric),
        });
      })
      .catch((e: unknown) => !cancelled && setError(errorMessage(e)))
      .finally(() => !cancelled && setLoading(false));
    return () => {
      cancelled = true;
    };
  }, [questionId]);

  const maxMarks = Number(form.maxMarks);
  const rubricCheck = checkRubric(form.rubric, maxMarks);

  function set<K extends keyof FormState>(key: K, value: FormState[K]) {
    setForm((f) => ({ ...f, [key]: value }));
  }

  async function onDraft() {
    const question = form.prompt.trim() || form.title.trim();
    if (!question) {
      setDraftError('Write the question prompt first.');
      return;
    }
    setDrafting(true);
    setDraftError(null);
    try {
      const d = await api.draft({
        question,
        total_marks: maxMarks > 0 ? maxMarks : undefined,
      });
      setForm((f) => ({ ...f, referenceAnswer: d.model_answer, rubric: rowsFromPoints(d.rubric) }));
      setDraftInfo({ model: d.model, sources: d.sources });
    } catch (e) {
      setDraftError(errorMessage(e));
    } finally {
      setDrafting(false);
    }
  }

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (!rubricCheck.ok) {
      setError(rubricCheck.message);
      return;
    }
    setSaving(true);
    setError(null);
    const body: QuestionCreate = {
      subject_id: form.subjectId ? Number(form.subjectId) : null,
      title: form.title.trim(),
      prompt: form.prompt.trim(),
      reference_answer: form.referenceAnswer.trim(),
      max_marks: maxMarks,
      rubric: rowsToPoints(form.rubric),
      use_course_material: form.useCourseMaterial,
      is_published: form.isPublished,
    };
    try {
      const q = questionId === null ? await api.createQuestion(body) : await api.updateQuestion(questionId, body);
      navigate(`/teacher/questions/${q.id}`);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setSaving(false);
    }
  }

  if (loading) return <Spinner label="Loading question" />;

  return (
    <>
      <PageHeader title={questionId === null ? 'New question' : 'Edit question'} />
      <form onSubmit={onSubmit} className="space-y-5">
        <Card className="space-y-4">
          <SubjectSelect value={form.subjectId} onChange={(v) => set('subjectId', v)} />
          <Field label="Title" htmlFor="title">
            <input
              id="title"
              required
              maxLength={200}
              className={inputClass}
              value={form.title}
              onChange={(e) => set('title', e.target.value)}
            />
          </Field>
          <Field label="Question prompt" htmlFor="prompt">
            <textarea
              id="prompt"
              required
              rows={3}
              maxLength={5000}
              className={inputClass}
              value={form.prompt}
              onChange={(e) => set('prompt', e.target.value)}
            />
          </Field>
          <Field label="Max marks" htmlFor="max_marks" hint="Between 0 (exclusive) and 100.">
            <input
              id="max_marks"
              type="number"
              required
              min={0.01}
              max={100}
              step="any"
              className={`${inputClass} max-w-[10rem]`}
              value={form.maxMarks}
              onChange={(e) => set('maxMarks', e.target.value)}
            />
          </Field>
          <div className="rounded-md border border-indigo-200 bg-indigo-50 p-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-sm text-indigo-950">
                Fill the reference answer and rubric from your uploaded course material.
              </p>
              <Button variant="secondary" onClick={onDraft} disabled={drafting}>
                {drafting ? 'Drafting…' : 'Draft from course material'}
              </Button>
            </div>
            <div className="mt-2 space-y-2">
              <ErrorAlert message={draftError} />
              {draftInfo && (
                <>
                  <Notice>
                    Draft by {draftInfo.model} filled in below. Check it before saving.
                  </Notice>
                  {draftInfo.sources.length > 0 && (
                    <details className="text-sm">
                      <summary className="cursor-pointer font-medium text-indigo-900">
                        Sources ({draftInfo.sources.length})
                      </summary>
                      <ul className="mt-2 space-y-2">
                        {draftInfo.sources.map((s, i) => (
                          <li key={i} className="rounded border border-slate-200 bg-white p-2">
                            <p className="text-xs font-medium text-slate-600">
                              {s.document} · similarity {s.score.toFixed(2)}
                            </p>
                            <p className="mt-1 whitespace-pre-wrap text-slate-800">{s.text}</p>
                          </li>
                        ))}
                      </ul>
                    </details>
                  )}
                </>
              )}
            </div>
          </div>
          <Field label="Reference answer" htmlFor="reference_answer">
            <textarea
              id="reference_answer"
              required
              rows={4}
              maxLength={5000}
              className={inputClass}
              value={form.referenceAnswer}
              onChange={(e) => set('referenceAnswer', e.target.value)}
            />
          </Field>
          <div className="flex flex-col gap-2 sm:flex-row sm:gap-6">
            <label className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={form.isPublished}
                onChange={(e) => set('isPublished', e.target.checked)}
              />
              Published (visible to students)
            </label>
            <label className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={form.useCourseMaterial}
                onChange={(e) => set('useCourseMaterial', e.target.checked)}
              />
              Use course material when grading
            </label>
          </div>
        </Card>

        <Card>
          <RubricEditor rows={form.rubric} maxMarks={maxMarks} onChange={(rows) => set('rubric', rows)} />
        </Card>

        <ErrorAlert message={error} />
        <div className="flex gap-2">
          <Button type="submit" disabled={saving || !rubricCheck.ok}>
            {saving ? 'Saving…' : 'Save question'}
          </Button>
          <Link
            to={questionId === null ? '/teacher/questions' : `/teacher/questions/${questionId}`}
            className="rounded-md px-3 py-2 text-sm font-medium text-indigo-700 hover:bg-indigo-50"
          >
            Cancel
          </Link>
        </div>
      </form>
    </>
  );
}
