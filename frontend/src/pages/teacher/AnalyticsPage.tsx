import { useSearchParams } from 'react-router-dom';
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { api } from '../../api/client';
import { Card, ErrorAlert, PageHeader, Spinner, inputClass } from '../../components/ui';
import { useAsync } from '../../lib/useAsync';

const BAR_COLOR = '#4f46e5'; // indigo-600, single series
const AXIS = { fontSize: 12, fill: '#475569' }; // slate-600
const GRID = '#e2e8f0'; // slate-200

function pct(v: number | null): string {
  return v == null ? 'n/a' : `${Math.round(v * 100)}%`;
}

function Stat({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
      <p className="text-xs uppercase tracking-wide text-slate-600">{label}</p>
      <p className="mt-1 text-2xl font-semibold tabular-nums">{value}</p>
      {hint && <p className="mt-1 text-xs text-slate-600">{hint}</p>}
    </div>
  );
}

export function AnalyticsPage() {
  const [params, setParams] = useSearchParams();
  const raw = params.get('question_id');
  const questionId = raw ? Number(raw) : undefined;
  const questions = useAsync(() => api.listQuestions(), []);
  const { data, error, loading } = useAsync(() => api.analytics(questionId), [questionId]);

  const histogram =
    data?.score_histogram.counts.map((count, i) => {
      const lo = data.score_histogram.bins[i] ?? 0;
      const hi = data.score_histogram.bins[i + 1] ?? 1;
      return { range: `${Math.round(lo * 100)}-${Math.round(hi * 100)}%`, count };
    }) ?? [];
  const coverage = Object.entries(data?.per_point_coverage ?? {})
    .map(([point, share]) => ({ point, share: Math.round(share * 100) }))
    .sort((a, b) => a.share - b.share);

  return (
    <>
      <PageHeader
        title="Analytics"
        actions={
          <div>
            <label htmlFor="analytics-question" className="block text-xs font-medium text-slate-700">
              Question
            </label>
            <select
              id="analytics-question"
              className={inputClass}
              value={questionId ?? ''}
              onChange={(e) => setParams(e.target.value ? { question_id: e.target.value } : {})}
            >
              <option value="">All questions</option>
              {(questions.data ?? []).map((q) => (
                <option key={q.id} value={q.id}>
                  {q.title}
                </option>
              ))}
            </select>
          </div>
        }
      />
      <ErrorAlert message={error} />
      {loading && <Spinner label="Loading analytics" />}
      {data && !loading && (
        <div className="space-y-5">
          <div className="grid grid-cols-2 gap-3 md:grid-cols-3 lg:grid-cols-6">
            <Stat label="Submissions" value={String(data.submissions)} hint={`${data.graded} with a final score`} />
            <Stat label="Mean score" value={pct(data.mean_score_fraction)} hint="of max marks" />
            <Stat label="Review rate" value={pct(data.review_rate)} hint="flagged for review" />
            <Stat label="Override rate" value={pct(data.override_rate)} hint="score changed by a teacher" />
            <Stat
              label="Mean override delta"
              value={
                data.mean_override_delta == null
                  ? 'n/a'
                  : `${data.mean_override_delta > 0 ? '+' : ''}${data.mean_override_delta.toFixed(2)}`
              }
              hint="marks, final minus auto"
            />
            <Stat label="Injection flags" value={String(data.injection_flags)} hint="prompt-injection attempts" />
          </div>

          <Card>
            <h2 className="mb-3 text-lg font-semibold">Score distribution</h2>
            {data.submissions === 0 ? (
              <p className="text-sm text-slate-600">No submissions yet.</p>
            ) : (
              <div className="h-64" role="img" aria-label={`Score histogram: ${histogram.map((h) => `${h.range}: ${h.count}`).join(', ')}`}>
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={histogram} margin={{ top: 8, right: 8, bottom: 8, left: -16 }}>
                    <CartesianGrid vertical={false} stroke={GRID} />
                    <XAxis dataKey="range" tick={AXIS} tickLine={false} axisLine={{ stroke: GRID }} interval={0} angle={-30} textAnchor="end" height={48} />
                    <YAxis allowDecimals={false} tick={AXIS} tickLine={false} axisLine={false} />
                    <Tooltip cursor={{ fill: '#f1f5f9' }} formatter={(v) => [v, 'Answers']} labelFormatter={(l) => `Score ${String(l)}`} />
                    <Bar dataKey="count" fill={BAR_COLOR} radius={[4, 4, 0, 0]} maxBarSize={48} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </Card>

          <Card>
            <h2 className="mb-1 text-lg font-semibold">Per-point coverage</h2>
            <p className="mb-3 text-sm text-slate-600">Share of answers that fully covered each rubric point (lowest first).</p>
            {coverage.length === 0 ? (
              <p className="text-sm text-slate-600">No rubric breakdowns yet.</p>
            ) : (
              <>
                <div style={{ height: Math.max(120, coverage.length * 40 + 40) }} aria-hidden="true">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={coverage} layout="vertical" margin={{ top: 4, right: 24, bottom: 4, left: 8 }}>
                      <CartesianGrid horizontal={false} stroke={GRID} />
                      <XAxis type="number" domain={[0, 100]} unit="%" tick={AXIS} tickLine={false} axisLine={{ stroke: GRID }} />
                      <YAxis
                        type="category"
                        dataKey="point"
                        width={180}
                        tick={AXIS}
                        tickLine={false}
                        axisLine={false}
                        tickFormatter={(t: string) => (t.length > 28 ? `${t.slice(0, 27)}…` : t)}
                      />
                      <Tooltip cursor={{ fill: '#f1f5f9' }} formatter={(v) => [`${String(v)}%`, 'Covered']} />
                      <Bar dataKey="share" fill={BAR_COLOR} radius={[0, 4, 4, 0]} maxBarSize={24} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
                <details className="mt-3 text-sm">
                  <summary className="cursor-pointer font-medium text-indigo-800">Show as table</summary>
                  <table className="mt-2 w-full text-left">
                    <thead className="text-xs uppercase text-slate-600">
                      <tr>
                        <th scope="col" className="py-1 pr-3">Rubric point</th>
                        <th scope="col" className="py-1 text-right">Covered</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {coverage.map((c) => (
                        <tr key={c.point}>
                          <td className="py-1 pr-3">{c.point}</td>
                          <td className="py-1 text-right tabular-nums">{c.share}%</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </details>
              </>
            )}
          </Card>
        </div>
      )}
    </>
  );
}
