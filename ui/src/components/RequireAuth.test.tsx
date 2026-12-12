import { render, screen } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import { user } from '../../tests/fixtures';
import type { AuthStatus } from '../auth/AuthContext';
import type { Role } from '../types';
import { RequireAuth } from './RequireAuth';

const state = vi.hoisted(() => ({ status: 'authenticated', user: null as unknown }));
vi.mock('../auth/AuthContext', () => ({ useAuth: () => state }));

function renderGuard(status: AuthStatus, role: Role = 'resident', roles?: Role[]) {
  state.status = status;
  state.user = status === 'authenticated' ? user({ role }) : null;
  render(
    <MemoryRouter initialEntries={['/secret']}>
      <Routes>
        <Route path="/login" element={<p>login page</p>} />
        <Route path="/change-password" element={<p>change page</p>} />
        <Route element={<RequireAuth roles={roles} />}>
          <Route path="/secret" element={<p>secret page</p>} />
        </Route>
      </Routes>
    </MemoryRouter>,
  );
}

describe('RequireAuth', () => {
  it('waits while the session is loading', () => {
    renderGuard('loading');
    expect(screen.getByRole('status')).toBeInTheDocument();
  });
  it('sends anonymous visitors to log in', () => {
    renderGuard('anonymous');
    expect(screen.getByText('login page')).toBeInTheDocument();
  });
  it('sends must-change accounts to change their password', () => {
    renderGuard('must-change');
    expect(screen.getByText('change page')).toBeInTheDocument();
  });
  it('lets an allowed role in', () => {
    renderGuard('authenticated', 'crew', ['crew', 'admin']);
    expect(screen.getByText('secret page')).toBeInTheDocument();
  });
  it('shows a notice to a role that is not allowed', () => {
    renderGuard('authenticated', 'resident', ['admin']);
    expect(screen.getByRole('alert')).toHaveTextContent('Not allowed');
    expect(screen.queryByText('secret page')).not.toBeInTheDocument();
  });
});
