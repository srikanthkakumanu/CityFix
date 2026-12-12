import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { issue } from '../../tests/fixtures';
import { IssueCard } from './IssueCard';

describe('IssueCard', () => {
  it('shows the score and the escalated flag exactly as the API returned them', () => {
    render(<IssueCard issue={issue({ priority_score: 15, escalated: true, duplicates: 6 })} />);
    expect(screen.getByText('15.0')).toBeInTheDocument();
    expect(screen.getByText(/Escalated/)).toBeInTheDocument();
    expect(screen.getByText('7')).toBeInTheDocument(); // original report plus 6 duplicates
  });

  it('does not recompute: a score that disagrees with the formula is still shown as given', () => {
    // Pothole, 0 duplicates would be 5 by the policy; the UI must show what the API said.
    render(<IssueCard issue={issue({ priority_score: 99, escalated: false })} />);
    expect(screen.getByText('99.0')).toBeInTheDocument();
    expect(screen.queryByText(/Escalated/)).not.toBeInTheDocument();
  });

  it('shows 14.0 as not escalated', () => {
    render(<IssueCard issue={issue({ priority_score: 14, escalated: false })} />);
    expect(screen.getByText('14.0')).toBeInTheDocument();
    expect(screen.queryByText(/Escalated/)).not.toBeInTheDocument();
  });

  it('shows the address, falling back to coordinates', () => {
    const { rerender } = render(<IssueCard issue={issue()} />);
    expect(screen.getByText('12 Elm St')).toBeInTheDocument();
    rerender(<IssueCard issue={issue({ address: null })} />);
    expect(screen.getByText('40.71280, -74.00600')).toBeInTheDocument();
  });

  it('shows reporter contact only when the API sent it', () => {
    const { rerender } = render(<IssueCard issue={issue({ reporter_contact: '555-0100' })} />);
    expect(screen.getByText('555-0100')).toBeInTheDocument();
    rerender(<IssueCard issue={issue({ reporter_contact: null })} />);
    expect(screen.queryByText('Reporter contact')).not.toBeInTheDocument();
  });

  it('offers duplicate and status actions as callbacks', async () => {
    const onDuplicate = vi.fn();
    const onStatus = vi.fn();
    render(
      <IssueCard issue={issue()} canUpdateStatus onDuplicate={onDuplicate} onStatus={onStatus} />,
    );
    await userEvent.click(screen.getByRole('button', { name: 'I see this too' }));
    await userEvent.click(screen.getByRole('button', { name: 'Mark resolved' }));
    expect(onDuplicate).toHaveBeenCalledOnce();
    expect(onStatus).toHaveBeenCalledWith(expect.objectContaining({ id: issue().id }), 'resolved');
  });

  it('has no actions for a resolved issue or for a resident', () => {
    render(
      <IssueCard
        issue={issue({ status: 'resolved' })}
        canUpdateStatus
        onDuplicate={vi.fn()}
        onStatus={vi.fn()}
      />,
    );
    expect(screen.queryByRole('button')).not.toBeInTheDocument();
  });
});
