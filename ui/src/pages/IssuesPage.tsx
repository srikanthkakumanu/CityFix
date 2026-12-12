import { useState } from 'react';
import { api } from '../api/client';
import { useAuth } from '../auth/AuthContext';
import { ErrorMessage, Loading } from '../components/Feedback';
import { IssueCard } from '../components/IssueCard';
import { IssueMap } from '../components/IssueMap';
import { messageOf, useResource } from '../hooks';
import type { Issue, IssueStatus } from '../types';

export function IssuesPage({ queue = false }: { queue?: boolean }) {
  const { user } = useAuth();
  const { data, error, loading, reload } = useResource(() =>
    queue ? api.emergencyQueue() : api.issues(),
  );
  const [actionError, setActionError] = useState<string | null>(null);
  const staff = user?.role === 'crew' || user?.role === 'admin';

  async function act(run: () => Promise<Issue>) {
    setActionError(null);
    try {
      await run();
      reload();
    } catch (e) {
      setActionError(messageOf(e));
    }
  }

  if (loading && !data) return <Loading label="Loading issues" />;
  if (error)
    return <ErrorMessage message={`Could not load issues: ${error.message}`} onRetry={reload} />;
  const issues = data ?? [];

  return (
    <section aria-labelledby="issues-title">
      <h1 id="issues-title">{queue ? 'Emergency queue' : staff ? 'All issues' : 'Your reports'}</h1>
      {actionError && <ErrorMessage message={actionError} />}
      {issues.length === 0 ? (
        <p>
          {queue
            ? 'No issues are waiting in the emergency queue.'
            : 'There are no issues to show yet.'}
        </p>
      ) : (
        <>
          <IssueMap issues={issues} />
          <ul>
            {issues.map((issue) => (
              <li key={issue.id}>
                <IssueCard
                  issue={issue}
                  canUpdateStatus={staff}
                  onDuplicate={(i) => void act(() => api.addDuplicate(i.id))}
                  onStatus={(i, status: IssueStatus) => void act(() => api.setStatus(i.id, status))}
                />
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}
