import { useEffect, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import { api, errorMessage } from '../api/client';
import type { BatchJobOut, SubmissionOut } from '../api/types';
import { Button, ErrorAlert, Field, formatScore, inputClass } from './ui';

const POLL_MS = 1000;

function isDone(job: BatchJobOut): boolean {
  return job.status === 'succeeded' || job.status === 'failed';
}

/** Upload a CSV of answers, poll the job every second, then list the graded submissions. */
export function BatchUpload({ questionId }: { questionId: number }) {
  const fileRef = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [job, setJob] = useState<BatchJobOut | null>(null);
  const [subs, setSubs] = useState<SubmissionOut[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);

  const jobId = job?.id;
  const jobDone = job ? isDone(job) : false;

  // Poll while the job runs.
  useEffect(() => {
    if (jobId === undefined || jobDone) return;
    const timer = window.setInterval(() => {
      api
        .getBatchJob(jobId)
        .then(setJob)
        .catch((e: unknown) => setError(errorMessage(e)));
    }, POLL_MS);
    return () => window.clearInterval(timer);
  }, [jobId, jobDone]);

  // Load the job's submissions once it finishes.
  useEffect(() => {
    if (jobId === undefined || !jobDone) return;
    let cancelled = false;
    api
      .listSubmissions({ batch_job_id: jobId, limit: 500 })
      .then((s) => !cancelled && setSubs(s))
      .catch((e: unknown) => !cancelled && setError(errorMessage(e)));
    return () => {
      cancelled = true;
    };
  }, [jobId, jobDone]);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (!file) return;
    setUploading(true);
    setError(null);
    setJob(null);
    setSubs(null);
    try {
      setJob(await api.uploadBatch(questionId, file));
      setFile(null);
      if (fileRef.current) fileRef.current.value = '';
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setUploading(false);
    }
  }

  const pct = job && job.total > 0 ? Math.round((job.processed / job.total) * 100) : 0;

  return (
    <div className="space-y-4">
      <form onSubmit={onSubmit} className="space-y-3">
        <Field
          label="CSV file"
          htmlFor="batch-file"
          hint={
            <>
              Columns: <code>answer</code> and optionally <code>student_ref</code>.
            </>
          }
        >
          <input
            id="batch-file"
            ref={fileRef}
            type="file"
            accept=".csv,text/csv"
            className={`${inputClass} file:mr-3 file:rounded file:border-0 file:bg-slate-100 file:px-2 file:py-1`}
            onChange={(e) => setFile(e.target.files?.[0] ?? null)}
          />
        </Field>
        <Button type="submit" disabled={!file || uploading || (job !== null && !jobDone)}>
          {uploading ? 'Uploading…' : 'Upload and grade'}
        </Button>
      </form>
      <ErrorAlert message={error} />

      {job && (
        <div className="space-y-2">
          <div className="flex flex-wrap justify-between gap-2 text-sm">
            <span>
              Job #{job.id} ({job.filename}): <strong className="capitalize">{job.status}</strong>
            </span>
            <span className="tabular-nums text-slate-700">
              {job.processed} / {job.total} processed · {job.flagged} flagged · {job.failed} failed
            </span>
          </div>
          <div
            className="h-3 w-full overflow-hidden rounded-full bg-slate-200"
            role="progressbar"
            aria-label="Batch grading progress"
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={pct}
          >
            <div
              className={`h-full transition-all ${job.status === 'failed' ? 'bg-red-600' : 'bg-indigo-600'}`}
              style={{ width: `${jobDone && job.status === 'succeeded' ? 100 : pct}%` }}
            />
          </div>
          {job.error && <ErrorAlert message={job.error} />}
        </div>
      )}

      {subs && (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[36rem] text-left text-sm">
            <caption className="mb-2 text-left text-sm font-semibold">
              Graded submissions ({subs.length})
            </caption>
            <thead className="border-b border-slate-200 text-xs uppercase text-slate-600">
              <tr>
                <th scope="col" className="py-2 pr-3">Student</th>
                <th scope="col" className="py-2 pr-3">Answer</th>
                <th scope="col" className="py-2 pr-3 text-right">Score</th>
                <th scope="col" className="py-2 pr-3 text-right">Confidence</th>
                <th scope="col" className="py-2">Review</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 align-top">
              {subs.map((s) => {
                const score = s.final_score ?? s.auto_score;
                return (
                  <tr key={s.id}>
                    <td className="py-2 pr-3">{s.student_ref ?? '-'}</td>
                    <td className="max-w-md py-2 pr-3">
                      <p className="line-clamp-2">{s.answer}</p>
                    </td>
                    <td className="whitespace-nowrap py-2 pr-3 text-right tabular-nums">
                      {score == null ? '-' : `${formatScore(score)} / ${formatScore(s.max_marks)}`}
                    </td>
                    <td className="py-2 pr-3 text-right tabular-nums">
                      {s.confidence == null ? '-' : `${Math.round(s.confidence * 100)}%`}
                    </td>
                    <td className="py-2">
                      {s.needs_review ? (
                        <span className="rounded-full bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-900">
                          Needs review
                        </span>
                      ) : (
                        <span className="text-xs text-slate-600">OK</span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
