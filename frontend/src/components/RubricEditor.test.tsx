import { useState } from 'react';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { RubricEditor } from './RubricEditor';
import type { RubricRow } from '../lib/rubric';

function Harness({ maxMarks }: { maxMarks: number }) {
  const [rows, setRows] = useState<RubricRow[]>([]);
  return <RubricEditor rows={rows} maxMarks={maxMarks} onChange={setRows} />;
}

describe('RubricEditor', () => {
  it('updates the total check live as points are added and edited', async () => {
    const user = userEvent.setup();
    render(<Harness maxMarks={3} />);
    const check = () => screen.getByTestId('rubric-check');

    expect(check()).toHaveTextContent('No rubric');

    await user.click(screen.getByRole('button', { name: 'Add point' }));
    await user.type(screen.getByLabelText('Point 1'), 'Defines the term');
    expect(check()).toHaveTextContent('Rubric total 1 does not match max marks 3');

    await user.click(screen.getByRole('button', { name: 'Add point' }));
    await user.type(screen.getByLabelText('Point 2'), 'Gives an example');
    const marks = screen.getAllByLabelText('Marks');
    await user.clear(marks[1]!);
    await user.type(marks[1]!, '2');
    expect(check()).toHaveTextContent('Rubric total 3 matches max marks');

    await user.click(screen.getByRole('button', { name: 'Remove point 2' }));
    expect(screen.queryByLabelText('Point 2')).not.toBeInTheDocument();
    expect(check()).toHaveTextContent('does not match');
  });
});
