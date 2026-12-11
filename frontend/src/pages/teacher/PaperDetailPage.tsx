import { useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { api, errorMessage } from '../../api/client';
import type { BatchJobOut, PaperResultsOut } from '../../api/types';
import { SubjectBadge } from '../../components/SubjectSelect';
import { Button, Card, ErrorAlert, Notice, PageHeader, Spinner, formatScore, inputClass } from '../../components/ui';
import { useAsync } from '../../lib/useAsync';

function saveCsv(name: string, rows: string[][]) {
  const esc = (v: string) => `"${(/^[=+\-@]/.test(v) ? `'${v}` : v).replace(/"/g, '""')}"`;
  const url = URL.createObjectURL(new Blob([rows.map((r) => r.map(esc).join(',')).join('\n')], { type: 'text/csv' }));
  const a = document.createElement('a');
  a.href = url;
  a.download = name;
  a.click();
  URL.revokeObjectURL(url);
}

function exportResults(r: PaperResultsOut) {
  saveCsv(`results-paper-${r.paper_id}.csv`, [
    ['student', ...r.question_marks.map((m, i) => `Q${i + 1} (${formatScore(m)})`), `total (${formatScore(r.out_of)})`, 'percentage', 'pending_review'],
    ...r.students.map((s) => [
      s.student,
      ...s.scores.map((x) => (x == null ? '' : formatScore(x))),
      formatScore(s.total),
      String(s.percentage),
      String(s.pending_review),
    ]),
  ]);
}

const FINISHED = ['succeeded', 'failed'];

export function PaperDetailPage() {
  const id = Number(useParams().id);
  const navigate = useNavigate();
  const paper = useAsync(() => api.getPaper(id), [id]);
  const results = useAsync(() => api.paperResults(id), [id]);
  const [file, setFile] = useState<File | null>(null);
  const [jobs, setJobs] = useState<BatchJobOut[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const running = jobs.some((j) => !FINISHED.includes(j.status));
  const reloadResults = results.reload;

  useEffect(() => {
    if (!running) return;
    const t = setTimeout(() => {
      Promise.all(jobs.map((j) => (FINISHED.includes(j.status) ? j : api.getBatchJob(j.id))))
        .then((next) => {
          setJobs(next);
          reloadResults();
        })
        .catch((e: unknown) => setError(errorMessage(e)));
    }, 2000);
    return () => clearTimeout(t);
  }, [jobs, running, reloadResults]);

  async function act(fn: () => Promise<void>) {
    setError(null);
    setNotice(null);
    try {
      await fn();
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  if (paper.error) return <ErrorAlert message={paper.error} />;
  const p = paper.data;
  if (!p) return <Spinner label="Loading paper" />;
  const r = results.data;
  const pending = r?.students.reduce((a, s) => a + s.pending_review, 0) ?? 0;
  const done = jobs.reduce((a, j) => a + j.processed, 0);
  const total = jobs.reduce((a, j) => a + j.total, 0);

  function sampleCsv() {
    const header = ['student_ref', ...p!.questions.map((_, i) => `q${i + 1}`)];
    const row = (ref: string) => [ref, ...p!.questions.map((_, i) => `answer of ${ref} to question ${i + 1}`)];
    saveCsv(`class-answers-paper-${id}.csv`, [header, row('R001'), row('R002')]);
  }

  async function uploadClass(e: FormEvent) {
    e.preventDefault();
    if (!file) return;
    await act(async () => setJobs(await api.batchPaper(id, file)));
  }

  return (
    <>
      <PageHeader
        title={p.title}
        actions={
          <>
            <Button
              onClick={() =>
                void act(async () => {
                  await api.updatePaper(id, { is_published: !p.is_published });
                  paper.reload();
                })
              }
            >
              {p.is_published ? 'Unpublish' : 'Publish to students'}
            </Button>
            <Button
              variant="danger"
              onClick={() => {
                if (!window.confirm('Delete this paper, its questions and all answers?')) return;
                void act(async () => {
                  await api.deletePaper(id);
                  navigate('/teacher/papers');
                });
              }}
            >
              Delete
            </Button>
          </>
        }
      />
      <div className="mb-4 flex flex-wrap items-center gap-3 text-sm text-slate-600">
        <SubjectBadge subject={p.subject} />
        <span>
          {p.question_count} questions · {formatScore(p.total_marks)} marks · {p.is_published ? 'Published' : 'Draft (students cannot see it)'}
        </span>
      </div>
      <div className="space-y-3">
        <ErrorAlert message={error ?? results.error} />
        {notice && <Notice>{notice}</Notice>}
      </div>

      <Card className="mt-4">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h2 className="font-semibold">Results: marks and totals</h2>
          <div className="flex flex-wrap gap-2">
            <Button variant="secondary" onClick={reloadResults}>
              Refresh
            </Button>
            <Button
              variant="secondary"
              disabled={!pending}
              onClick={() =>
                void act(async () => {
                  const res = await api.acceptPaper(id);
                  setNotice(`Accepted ${res.accepted} automatic scores. Students can now see them.`);
                  reloadResults();
                })
              }
            >
              Accept all pending ({pending})
            </Button>
            <Button variant="secondary" disabled={!r?.students.length} onClick={() => r && exportResults(r)}>
              Export CSV
            </Button>
          </div>
        </div>
        {!r ? (
          <Spinner label="Loading results" />
        ) : r.students.length === 0 ? (
          <p className="text-sm text-slate-600">No answers yet. Publish the paper, or upload your class’s answers below.</p>
        ) : (
          <>
            <p className="mb-3 text-sm text-slate-700">
              {r.students.length} students · average {formatScore(r.average ?? 0)} · highest {formatScore(r.highest ?? 0)} · lowest{' '}
              {formatScore(r.lowest ?? 0)} (out of {formatScore(r.out_of)})
            </p>
            <div className="overflow-x-auto">
              <table className="min-w-full text-sm">
                <thead className="bg-slate-50 text-left text-xs uppercase tracking-wide text-slate-500">
                  <tr>
                    <th className="px-3 py-2 font-medium">Student</th>
                    {r.question_marks.map((m, i) => (
                      <th key={i} className="px-3 py-2 text-right font-medium">
                        Q{i + 1} /{formatScore(m)}
                      </th>
                    ))}
                    <th className="px-3 py-2 text-right font-medium">Total /{formatScore(r.out_of)}</th>
                    <th className="px-3 py-2 text-right font-medium">%</th>
                    <th className="px-3 py-2 font-medium">Review</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {r.students.map((s) => (
                    <tr key={s.student}>
                      <td className="px-3 py-2 font-medium">{s.student}</td>
                      {s.scores.map((x, i) => (
                        <td key={i} className="px-3 py-2 text-right tabular-nums">
                          {x == null ? '–' : formatScore(x)}
                        </td>
                      ))}
                      <td className="px-3 py-2 text-right text-base font-bold tabular-nums">{formatScore(s.total)}</td>
                      <td className="px-3 py-2 text-right tabular-nums">{s.percentage}%</td>
                      <td className="px-3 py-2 text-xs">
                        {s.pending_review ? (
                          <Link to="/teacher/review" className="rounded-full bg-amber-100 px-2 py-0.5 font-medium text-amber-800">
                            {s.pending_review} pending
                          </Link>
                        ) : (
                          <span className="text-emerald-700">done</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
      </Card>

      <Card className="mt-4">
        <h2 className="mb-1 font-semibold">Grade a whole class (CSV)</h2>
        <p className="mb-3 text-sm text-slate-600">
          Columns: student_ref, q1, q2, … one row per student.{' '}
          <button type="button" onClick={sampleCsv} className="font-medium text-indigo-700 underline">
            Download a template
          </button>
        </p>
        <form onSubmit={uploadClass} className="flex flex-wrap items-center gap-3">
          <input aria-label="Class answers CSV" type="file" accept=".csv" required className={`${inputClass} max-w-md`} onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
          <Button type="submit" disabled={!file || running}>
            {running ? 'Grading…' : 'Upload and grade'}
          </Button>
        </form>
        {jobs.length > 0 && (
          <p role="status" className="mt-3 text-sm font-medium">
            {running ? 'Grading' : 'Finished'}: {done} / {total} answers
          </p>
        )}
      </Card>

      <h2 className="mb-3 mt-6 text-lg font-semibold">Questions</h2>
      <ol className="space-y-3">
        {p.questions.map((q, i) => (
          <li key={q.id}>
            <Card>
              <div className="flex items-start justify-between gap-3">
                <p className="font-medium">
                  Q{i + 1}. {q.prompt}
                </p>
                <span className="shrink-0 text-sm text-slate-600">{formatScore(q.max_marks)} marks</span>
              </div>
              <p className="mt-2 text-sm text-slate-600">
                <span className="font-medium">Model answer:</span> {q.reference_answer}
              </p>
              <Link to={`/teacher/questions/${q.id}/edit`} className="mt-2 inline-block text-sm font-medium text-indigo-700 underline">
                Edit question and rubric
              </Link>
            </Card>
          </li>
        ))}
      </ol>
    </>
  );
}
