import { useState } from 'react';
import type { FormEvent } from 'react';
import { api } from '../api/client';
import { ErrorMessage, Loading } from '../components/Feedback';
import { ROLES } from '../format';
import { messageOf, useResource } from '../hooks';
import type { Role } from '../types';
import { passwordProblem } from '../validation';

export function AdminPage() {
  const { data, error, loading, reload } = useResource(() => api.users());
  const [notice, setNotice] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [role, setRole] = useState<Role>('crew');

  async function run(action: () => Promise<unknown>, success: string) {
    setProblem(null);
    setNotice(null);
    try {
      await action();
      setNotice(success);
      reload();
    } catch (e) {
      setProblem(messageOf(e));
    }
  }

  async function create(event: FormEvent) {
    event.preventDefault();
    const bad = passwordProblem(password);
    if (bad) return setProblem(bad);
    await run(() => api.createUser(username, password, role), 'User created.');
    setUsername('');
    setPassword('');
  }

  if (loading && !data) return <Loading label="Loading users" />;
  if (error)
    return <ErrorMessage message={`Could not load users: ${error.message}`} onRetry={reload} />;

  return (
    <section aria-labelledby="admin-title">
      <h1 id="admin-title">Users</h1>
      {problem && <ErrorMessage message={problem} />}
      {notice && <p role="status">{notice}</p>}
      <table>
        <thead>
          <tr>
            <th scope="col">Username</th>
            <th scope="col">Role</th>
            <th scope="col">Actions</th>
          </tr>
        </thead>
        <tbody>
          {(data ?? []).map((u) => (
            <tr key={u.id}>
              <td>
                {u.username}
                {u.must_change_password && ' (must change password)'}
              </td>
              <td>
                <select
                  aria-label={`Role for ${u.username}`}
                  value={u.role}
                  onChange={(e) =>
                    void run(
                      () => api.assignRole(u.id, e.target.value as Role),
                      `Role updated for ${u.username}.`,
                    )
                  }
                >
                  {ROLES.map((r) => (
                    <option key={r} value={r}>
                      {r}
                    </option>
                  ))}
                </select>
              </td>
              <td>
                <button
                  type="button"
                  onClick={() => {
                    if (
                      window.confirm(
                        `Reset the password for ${u.username}? They must choose a new one at next login.`,
                      )
                    ) {
                      void run(() => api.resetPassword(u.id), `Password reset for ${u.username}.`);
                    }
                  }}
                >
                  Reset password for {u.username}
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>

      <form onSubmit={(e) => void create(e)} aria-labelledby="create-title">
        <h2 id="create-title">Create a user</h2>
        <label>
          Username
          <input value={username} onChange={(e) => setUsername(e.target.value)} required />
        </label>
        <label>
          Password (at least 8 characters)
          <input
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoComplete="new-password"
            required
          />
        </label>
        <label>
          Role
          <select value={role} onChange={(e) => setRole(e.target.value as Role)}>
            {ROLES.map((r) => (
              <option key={r} value={r}>
                {r}
              </option>
            ))}
          </select>
        </label>
        <button type="submit">Create user</button>
      </form>
    </section>
  );
}
