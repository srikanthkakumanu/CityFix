import { Link, Outlet, useNavigate } from 'react-router-dom';
import { useAuth } from '../auth/AuthContext';

/** Navigation reflects the role for convenience only; the server enforces every permission. */
export function Layout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const staff = user?.role === 'crew' || user?.role === 'admin';

  return (
    <>
      <header>
        <nav aria-label="Main">
          <Link to="/issues">Issues</Link> <Link to="/issues/new">Report an issue</Link>
          {staff && <Link to="/queue">Emergency queue</Link>}
          {user?.role === 'admin' && <Link to="/admin">Users</Link>}
        </nav>
        {user && (
          <p>
            Signed in as <strong>{user.username}</strong> ({user.role}){' '}
            <button
              type="button"
              onClick={() => {
                void logout().finally(() => navigate('/login'));
              }}
            >
              Log out
            </button>
          </p>
        )}
      </header>
      <main>
        <Outlet />
      </main>
    </>
  );
}
