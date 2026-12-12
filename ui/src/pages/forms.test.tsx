import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ChangePasswordPage } from './ChangePasswordPage';
import { LoginPage } from './LoginPage';
import { SignUpPage } from './SignUpPage';

const auth = vi.hoisted(() => ({
  status: 'anonymous',
  user: null,
  login: vi.fn(),
  signup: vi.fn(),
  logout: vi.fn(),
  changePassword: vi.fn(),
}));
vi.mock('../auth/AuthContext', () => ({ useAuth: () => auth }));

const wrap = (ui: React.ReactElement) => render(<MemoryRouter>{ui}</MemoryRouter>);

beforeEach(() => {
  auth.status = 'anonymous';
  auth.login.mockReset();
  auth.signup.mockReset();
  auth.changePassword.mockReset();
});

describe('LoginPage', () => {
  it('submits the credentials', async () => {
    auth.login.mockResolvedValue(undefined);
    wrap(<LoginPage />);
    await userEvent.type(screen.getByLabelText('Username'), 'alice');
    await userEvent.type(screen.getByLabelText('Password'), 'correct-horse-1');
    await userEvent.click(screen.getByRole('button', { name: 'Log in' }));
    expect(auth.login).toHaveBeenCalledWith('alice', 'correct-horse-1');
  });

  it('shows one generic message and clears the password on failure', async () => {
    auth.login.mockRejectedValue(new Error('no such user "alice"'));
    wrap(<LoginPage />);
    await userEvent.type(screen.getByLabelText('Username'), 'alice');
    await userEvent.type(screen.getByLabelText('Password'), 'wrong-password');
    await userEvent.click(screen.getByRole('button', { name: 'Log in' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Invalid username or password.');
    expect(screen.getByLabelText('Password')).toHaveValue('');
    expect(screen.queryByText(/no such user/)).not.toBeInTheDocument();
  });

  it('has a password input that is masked', () => {
    wrap(<LoginPage />);
    expect(screen.getByLabelText('Password')).toHaveAttribute('type', 'password');
  });
});

describe('SignUpPage', () => {
  it('blocks a 7-character password without calling the server', async () => {
    wrap(<SignUpPage />);
    await userEvent.type(screen.getByLabelText('Username'), 'bob.b');
    await userEvent.type(screen.getByLabelText(/Password/), 'a'.repeat(7));
    await userEvent.click(screen.getByRole('button', { name: 'Sign up' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('at least 8 characters');
    expect(auth.signup).not.toHaveBeenCalled();
  });

  it('accepts 8 characters, offers no role choice, and confirms', async () => {
    auth.signup.mockResolvedValue(undefined);
    wrap(<SignUpPage />);
    expect(screen.queryByLabelText(/role/i)).not.toBeInTheDocument();
    await userEvent.type(screen.getByLabelText('Username'), 'bob.b');
    await userEvent.type(screen.getByLabelText(/Password/), 'a'.repeat(8));
    await userEvent.click(screen.getByRole('button', { name: 'Sign up' }));
    expect(auth.signup).toHaveBeenCalledWith('bob.b', 'a'.repeat(8));
    expect(await screen.findByRole('status')).toHaveTextContent('Account created');
  });

  it('shows the server error, such as a taken username', async () => {
    auth.signup.mockRejectedValue(new Error('conflict'));
    wrap(<SignUpPage />);
    await userEvent.type(screen.getByLabelText('Username'), 'bob.b');
    await userEvent.type(screen.getByLabelText(/Password/), 'a'.repeat(8));
    await userEvent.click(screen.getByRole('button', { name: 'Sign up' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('conflict');
  });
});

describe('ChangePasswordPage', () => {
  async function fill(current: string, next: string, confirm: string) {
    await userEvent.type(screen.getByLabelText('Current password'), current);
    await userEvent.type(screen.getByLabelText(/^New password/), next);
    await userEvent.type(screen.getByLabelText('Confirm new password'), confirm);
    await userEvent.click(screen.getByRole('button', { name: 'Change password' }));
  }

  it('explains why the change is required after a reset', () => {
    auth.status = 'must-change';
    wrap(<ChangePasswordPage />);
    expect(screen.getByRole('note')).toHaveTextContent('administrator reset your password');
  });

  it('checks length and confirmation before calling the server', async () => {
    auth.status = 'must-change';
    wrap(<ChangePasswordPage />);
    await fill('123', 'short', 'short');
    expect(await screen.findByRole('alert')).toHaveTextContent('at least 8');
    await userEvent.clear(screen.getByLabelText(/^New password/));
    await userEvent.clear(screen.getByLabelText('Confirm new password'));
    await userEvent.type(screen.getByLabelText(/^New password/), 'long-enough-1');
    await userEvent.type(screen.getByLabelText('Confirm new password'), 'long-enough-2');
    await userEvent.click(screen.getByRole('button', { name: 'Change password' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('do not match');
    expect(auth.changePassword).not.toHaveBeenCalled();
  });

  it('sends the current and new password', async () => {
    auth.status = 'must-change';
    auth.changePassword.mockResolvedValue(undefined);
    wrap(<ChangePasswordPage />);
    await fill('123', 'long-enough-1', 'long-enough-1');
    expect(auth.changePassword).toHaveBeenCalledWith('123', 'long-enough-1');
  });
});
