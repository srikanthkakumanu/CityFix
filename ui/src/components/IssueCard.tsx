import { formatCoordinates, formatDate, formatScore, issueTypeLabel, statusLabel } from '../format';
import type { Issue, IssueStatus } from '../types';

interface Props {
  issue: Issue;
  canUpdateStatus?: boolean;
  onDuplicate?: (issue: Issue) => void;
  onStatus?: (issue: Issue, status: IssueStatus) => void;
}

const NEXT: Record<IssueStatus, IssueStatus[]> = {
  open: ['in_progress', 'resolved'],
  in_progress: ['open', 'resolved'],
  resolved: [],
};

/** Shows what the API returned. The score and the escalated flag are never recomputed here. */
export function IssueCard({ issue, canUpdateStatus, onDuplicate, onStatus }: Props) {
  const title = issueTypeLabel(issue.issue_type);
  return (
    <article aria-label={`${title} ${issue.id}`}>
      <h3>
        {title}
        {issue.escalated && <span className="badge"> Escalated</span>}
      </h3>
      <p>{issue.description}</p>
      <dl>
        <dt>Priority score</dt>
        <dd>{formatScore(issue.priority_score)}</dd>
        <dt>Status</dt>
        <dd>{statusLabel(issue.status)}</dd>
        <dt>Reports</dt>
        <dd>{issue.duplicates + 1}</dd>
        <dt>Location</dt>
        <dd>{issue.address ?? formatCoordinates(issue.latitude, issue.longitude)}</dd>
        <dt>Reported</dt>
        <dd>{formatDate(issue.reported_at)}</dd>
        {issue.reporter_contact && (
          <>
            <dt>Reporter contact</dt>
            <dd>{issue.reporter_contact}</dd>
          </>
        )}
      </dl>
      {issue.status !== 'resolved' && onDuplicate && (
        <button type="button" onClick={() => onDuplicate(issue)}>
          I see this too
        </button>
      )}
      {canUpdateStatus &&
        onStatus &&
        NEXT[issue.status].map((next) => (
          <button key={next} type="button" onClick={() => onStatus(issue, next)}>
            Mark {statusLabel(next).toLowerCase()}
          </button>
        ))}
    </article>
  );
}
