import { Navigate, Outlet } from 'react-router-dom';
import { useAuth } from '../auth/AuthContext';
import type { Role } from '../types';
import { Loading } from './Feedback';

/** Route guard for convenience. The API refuses the same calls on its own (401 and 403). */
export function RequireAuth({ roles }: { roles?: Role[] }) {
  const { status, user } = useAuth();
  if (status === 'loading') return <Loading />;
  if (status === 'anonymous') return <Navigate to="/login" replace />;
  if (status === 'must-change') return <Navigate to="/change-password" replace />;
  if (roles && user && !roles.includes(user.role)) {
    return (
      <div role="alert">
        <h1>Not allowed</h1>
        <p>Your account does not have access to this page.</p>
      </div>
    );
  }
  return <Outlet />;
}
