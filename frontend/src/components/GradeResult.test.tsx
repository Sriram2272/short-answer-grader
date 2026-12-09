import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import type { GradeOut, StudentSubmissionOut } from '../api/types';
import { GradeResult, fromGrade, fromStudentSubmission } from './GradeResult';

const breakdown = [
  {
    point_id: 'p1',
    text: 'Names the process',
    marks: 2,
    awarded: 2,
    status: 'covered' as const,
    match: 0.9,
    missing_keywords: [],
    feedback: 'Well explained.',
  },
  {
    point_id: 'p2',
    text: 'Explains the inputs',
    marks: 3,
    awarded: 0,
    status: 'missing' as const,
    match: 0.1,
    missing_keywords: ['carbon dioxide'],
    feedback: 'Mention what goes in.',
  },
];

describe('GradeResult', () => {
  it('shows "under review" instead of a score when the student score is null', () => {
    const sub: StudentSubmissionOut = {
      id: 1,
      question_id: 1,
      answer: 'x',
      score: null,
      max_marks: 5,
      feedback: ['Keep going'],
      breakdown,
      under_review: true,
      created_at: '2026-01-01T00:00:00Z',
    };
    render(<GradeResult grade={fromStudentSubmission(sub)} />);
    expect(screen.getByTestId('score')).toHaveTextContent('Under review');
    expect(screen.getByText('Explains the inputs')).toBeInTheDocument();
    expect(screen.getByText('Missing: carbon dioxide')).toBeInTheDocument();
  });

  it('renders score, chips, reasons and components for a full grade', () => {
    const grade: GradeOut = {
      score: 2.5,
      max_marks: 5,
      confidence: 0.42,
      needs_review: true,
      review_reasons: ['low confidence'],
      components: { classical: 0.5, semantic: 0.6, rubric: 0.4, llm: null },
      breakdown,
      feedback: ['Add more detail.'],
      injection_flagged: false,
      fusion: 'weighted',
    };
    render(<GradeResult grade={fromGrade(grade)} />);
    expect(screen.getByTestId('score')).toHaveTextContent('2.5 / 5');
    expect(screen.getByText('covered')).toBeInTheDocument();
    expect(screen.getByText('missing')).toBeInTheDocument();
    expect(screen.getByText('low confidence')).toBeInTheDocument();
    expect(screen.getByRole('meter', { name: 'Confidence' })).toHaveAttribute('aria-valuenow', '42');
    expect(screen.getByRole('meter', { name: 'LLM judge' })).toHaveAttribute('aria-valuetext', 'not available');
  });
});
