import { useState } from 'react';
import type { FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { useAuth } from '../auth/AuthContext';
import { ErrorMessage } from '../components/Feedback';
import { messageOf } from '../hooks';
import { passwordProblem } from '../validation';

export function SignUpPage() {
  const { signup } = useAuth();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    const problem = passwordProblem(password);
    if (problem) {
      setError(problem);
      return;
    }
    setError(null);
    try {
      await signup(username, password);
      setDone(true);
    } catch (e) {
      setError(messageOf(e));
    }
  }

  if (done) {
    return (
      <p role="status">
        Account created. <Link to="/login">Log in</Link> to report an issue.
      </p>
    );
  }

  return (
    <form onSubmit={(e) => void submit(e)} aria-labelledby="signup-title">
      <h1 id="signup-title">Create an account</h1>
      <p>
        Accounts created here are resident accounts. City staff accounts are set up by an
        administrator.
      </p>
      {error && <ErrorMessage message={error} />}
      <label>
        Username
        <input
          value={username}
          onChange={(e) => setUsername(e.target.value)}
          autoComplete="username"
          required
        />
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
      <button type="submit">Sign up</button>
      <p>
        Already have an account? <Link to="/login">Log in</Link>
      </p>
    </form>
  );
}
