import { useState } from 'react';
import type { FormEvent } from 'react';
import { Navigate, useNavigate } from 'react-router-dom';
import { useAuth } from '../auth/AuthContext';
import { ErrorMessage, Loading } from '../components/Feedback';
import { messageOf } from '../hooks';
import { passwordProblem } from '../validation';

export function ChangePasswordPage() {
  const { status, changePassword } = useAuth();
  const navigate = useNavigate();
  const [current, setCurrent] = useState('');
  const [next, setNext] = useState('');
  const [confirm, setConfirm] = useState('');
  const [error, setError] = useState<string | null>(null);

  if (status === 'loading') return <Loading />;
  if (status === 'anonymous') return <Navigate to="/login" replace />;

  async function submit(event: FormEvent) {
    event.preventDefault();
    const problem =
      passwordProblem(next) ?? (next !== confirm ? 'The new passwords do not match.' : null);
    if (problem) {
      setError(problem);
      return;
    }
    setError(null);
    try {
      await changePassword(current, next);
      navigate('/issues');
    } catch (e) {
      setError(messageOf(e));
    }
  }

  return (
    <form onSubmit={(e) => void submit(e)} aria-labelledby="change-title">
      <h1 id="change-title">Change your password</h1>
      {status === 'must-change' && (
        <p role="note">An administrator reset your password. Choose a new one to continue.</p>
      )}
      {error && <ErrorMessage message={error} />}
      <label>
        Current password
        <input
          type="password"
          value={current}
          onChange={(e) => setCurrent(e.target.value)}
          autoComplete="current-password"
          required
        />
      </label>
      <label>
        New password (at least 8 characters)
        <input
          type="password"
          value={next}
          onChange={(e) => setNext(e.target.value)}
          autoComplete="new-password"
          required
        />
      </label>
      <label>
        Confirm new password
        <input
          type="password"
          value={confirm}
          onChange={(e) => setConfirm(e.target.value)}
          autoComplete="new-password"
          required
        />
      </label>
      <button type="submit">Change password</button>
    </form>
  );
}
