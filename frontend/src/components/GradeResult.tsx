import type {
  Components,
  GradeOut,
  PointBreakdown,
  PointStatus,
  StudentSubmissionOut,
  SubmissionOut,
} from '../api/types';
import { Meter, formatScore } from './ui';

/** What GradeResult renders; built from a GradeOut, a teacher SubmissionOut or a student submission. */
export interface GradeView {
  /** null means the score is not available yet (under teacher review). */
  score: number | null;
  maxMarks: number;
  confidence?: number | null;
  needsReview?: boolean;
  underReview?: boolean;
  reviewReasons?: string[];
  components?: Components;
  breakdown: PointBreakdown[];
  feedback: string[];
  injectionFlagged?: boolean;
  /** Extra line under the score, such as "auto score" or an override reason. */
  scoreNote?: string;
}

export function fromGrade(g: GradeOut): GradeView {
  return {
    score: g.score,
    maxMarks: g.max_marks,
    confidence: g.confidence,
    needsReview: g.needs_review,
    reviewReasons: g.review_reasons,
    components: g.components,
    breakdown: g.breakdown,
    feedback: g.feedback,
    injectionFlagged: g.injection_flagged,
  };
}

export function fromSubmission(s: SubmissionOut): GradeView {
  const overridden = s.override_reason != null;
  return {
    score: s.final_score ?? s.auto_score,
    maxMarks: s.max_marks,
    confidence: s.confidence,
    needsReview: s.needs_review,
    reviewReasons: s.review_reasons,
    components: s.components,
    breakdown: s.breakdown,
    feedback: s.feedback,
    injectionFlagged: s.injection_flagged,
    scoreNote: overridden
      ? `Overridden (auto ${s.auto_score == null ? 'n/a' : formatScore(s.auto_score)}): ${s.override_reason}`
      : s.final_score == null
        ? 'Automatic score, not yet confirmed'
        : undefined,
  };
}

export function fromStudentSubmission(s: StudentSubmissionOut): GradeView {
  return {
    score: s.under_review ? null : (s.score ?? null),
    maxMarks: s.max_marks,
    underReview: s.under_review,
    breakdown: s.breakdown,
    feedback: s.feedback,
  };
}

const STATUS_STYLES: Record<PointStatus, string> = {
  covered: 'bg-emerald-100 text-emerald-800 ring-emerald-600/30',
  partial: 'bg-amber-100 text-amber-900 ring-amber-600/30',
  missing: 'bg-red-100 text-red-800 ring-red-600/30',
};

export function StatusChip({ status }: { status: PointStatus }) {
  return (
    <span
      className={`inline-block rounded-full px-2 py-0.5 text-xs font-medium capitalize ring-1 ring-inset ${STATUS_STYLES[status]}`}
    >
      {status}
    </span>
  );
}

const COMPONENT_ORDER = ['classical', 'semantic', 'rubric', 'llm'];
const COMPONENT_LABELS: Record<string, string> = {
  classical: 'Classical model',
  semantic: 'Semantic similarity',
  rubric: 'Rubric coverage',
  llm: 'LLM judge',
};

function confidenceColor(c: number): string {
  if (c >= 0.75) return 'bg-emerald-600';
  if (c >= 0.5) return 'bg-amber-500';
  return 'bg-red-600';
}

export function GradeResult({ grade }: { grade: GradeView }) {
  const components = grade.components ?? {};
  const componentKeys = [
    ...COMPONENT_ORDER.filter((k) => k in components),
    ...Object.keys(components).filter((k) => !COMPONENT_ORDER.includes(k)),
  ];
  const reasons = grade.reviewReasons ?? [];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-start gap-x-8 gap-y-3">
        <div>
          <p className="text-xs uppercase tracking-wide text-slate-600">Score</p>
          {grade.score == null ? (
            <p className="text-2xl font-semibold text-amber-800" data-testid="score">
              {grade.underReview === false ? 'Not scored' : 'Under review'}
            </p>
          ) : (
            <p className="text-3xl font-semibold tabular-nums" data-testid="score">
              {formatScore(grade.score)}
              <span className="text-lg font-normal text-slate-600"> / {formatScore(grade.maxMarks)}</span>
            </p>
          )}
          {grade.score == null && grade.underReview && (
            <p className="text-sm text-slate-600">A teacher is checking this answer. Your score will appear here.</p>
          )}
          {grade.scoreNote && <p className="mt-1 text-sm text-slate-600">{grade.scoreNote}</p>}
        </div>
        {grade.confidence != null && (
          <div className="min-w-[12rem] flex-1">
            <Meter label="Confidence" value={grade.confidence} colorClass={confidenceColor(grade.confidence)} />
          </div>
        )}
      </div>

      <div className="flex flex-wrap gap-2">
        {grade.needsReview && (
          <span className="rounded-full bg-amber-100 px-2.5 py-0.5 text-xs font-medium text-amber-900">
            Needs review
          </span>
        )}
        {grade.injectionFlagged && (
          <span className="rounded-full bg-red-100 px-2.5 py-0.5 text-xs font-medium text-red-800">
            Prompt-injection attempt flagged
          </span>
        )}
      </div>

      {reasons.length > 0 && (
        <div>
          <h3 className="text-sm font-semibold">Review reasons</h3>
          <ul className="mt-1 list-disc space-y-0.5 pl-5 text-sm text-slate-700">
            {reasons.map((r) => (
              <li key={r}>{r}</li>
            ))}
          </ul>
        </div>
      )}

      {grade.breakdown.length > 0 && (
        <div>
          <h3 className="mb-2 text-sm font-semibold">Per-point breakdown</h3>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[32rem] text-left text-sm">
              <thead className="border-b border-slate-200 text-xs uppercase text-slate-600">
                <tr>
                  <th scope="col" className="py-2 pr-3">Rubric point</th>
                  <th scope="col" className="py-2 pr-3">Status</th>
                  <th scope="col" className="py-2 pr-3 text-right">Marks</th>
                  <th scope="col" className="py-2">Feedback</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 align-top">
                {grade.breakdown.map((p) => (
                  <tr key={p.point_id}>
                    <td className="py-2 pr-3">{p.text}</td>
                    <td className="py-2 pr-3">
                      <StatusChip status={p.status} />
                    </td>
                    <td className="whitespace-nowrap py-2 pr-3 text-right tabular-nums">
                      {formatScore(p.awarded)} / {formatScore(p.marks)}
                    </td>
                    <td className="py-2 text-slate-700">
                      {p.feedback}
                      {p.missing_keywords.length > 0 && (
                        <p className="mt-1 text-xs text-slate-600">
                          Missing: {p.missing_keywords.join(', ')}
                        </p>
                      )}
                      {p.llm_justification && (
                        <p className="mt-1 text-xs text-slate-600">
                          LLM{p.llm_awarded != null ? ` (${formatScore(p.llm_awarded)})` : ''}:{' '}
                          {p.llm_justification}
                        </p>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {grade.feedback.length > 0 && (
        <div>
          <h3 className="text-sm font-semibold">Feedback</h3>
          <ul className="mt-1 list-disc space-y-0.5 pl-5 text-sm text-slate-700">
            {grade.feedback.map((f, i) => (
              <li key={i}>{f}</li>
            ))}
          </ul>
        </div>
      )}

      {componentKeys.length > 0 && (
        <div>
          <h3 className="mb-2 text-sm font-semibold">Grading components</h3>
          <div className="grid gap-3 sm:grid-cols-2">
            {componentKeys.map((k) => (
              <Meter key={k} label={COMPONENT_LABELS[k] ?? k} value={components[k]} />
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
