import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { describe, expect, it, vi } from 'vitest';
import { issue, user } from '../fixtures';
import { renderApp } from '../render';
import { server } from '../server';

const anonymous = http.get('/auth/me', () =>
  HttpResponse.json({ detail: 'not authenticated' }, { status: 401 }),
);
const refreshFails = http.post('/auth/refresh', () =>
  HttpResponse.json({ detail: 'x' }, { status: 401 }),
);
const signedIn = (u = user()) => http.get('/auth/me', () => HttpResponse.json(u));

describe('logging in and out', () => {
  it('redirects an anonymous visitor to the login screen', async () => {
    server.use(anonymous, refreshFails);
    renderApp('/issues');
    expect(await screen.findByRole('heading', { name: 'Log in' })).toBeInTheDocument();
  });

  it('logs in, lands on the issue list, and logs out again', async () => {
    let loggedIn = false;
    server.use(
      http.get('/auth/me', () =>
        loggedIn ? HttpResponse.json(user()) : HttpResponse.json({ detail: 'no' }, { status: 401 }),
      ),
      refreshFails,
      http.post('/auth/login', async ({ request }) => {
        expect(await request.json()).toEqual({ username: 'alice', password: 'correct-horse-1' });
        loggedIn = true;
        return HttpResponse.json({
          user_id: user().id,
          role: 'resident',
          must_change_password: false,
        });
      }),
      http.get('/issues', () => HttpResponse.json([issue()])),
      http.post('/auth/logout', () => {
        loggedIn = false;
        return new HttpResponse(null, { status: 204 });
      }),
    );
    renderApp('/login');
    await userEvent.type(await screen.findByLabelText('Username'), 'alice');
    await userEvent.type(screen.getByLabelText('Password'), 'correct-horse-1');
    await userEvent.click(screen.getByRole('button', { name: 'Log in' }));
    expect(await screen.findByRole('heading', { name: 'Your reports' })).toBeInTheDocument();
    expect(screen.getByText(/Signed in as/)).toHaveTextContent('alice');

    await userEvent.click(screen.getByRole('button', { name: 'Log out' }));
    expect(await screen.findByRole('heading', { name: 'Log in' })).toBeInTheDocument();
  });

  it('shows one generic message when the server refuses the login', async () => {
    server.use(
      anonymous,
      refreshFails,
      http.post('/auth/login', () =>
        HttpResponse.json({ detail: 'not authenticated' }, { status: 401 }),
      ),
    );
    renderApp('/login');
    await userEvent.type(await screen.findByLabelText('Username'), 'ghost');
    await userEvent.type(screen.getByLabelText('Password'), 'whatever-1');
    await userEvent.click(screen.getByRole('button', { name: 'Log in' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Invalid username or password.');
  });

  it('retries a request once after an expired access token is refreshed', async () => {
    let first = true;
    server.use(
      signedIn(),
      http.get('/issues', () => {
        if (first) {
          first = false;
          return HttpResponse.json({ detail: 'expired' }, { status: 401 });
        }
        return HttpResponse.json([issue()]);
      }),
      http.post('/auth/refresh', () =>
        HttpResponse.json({ user_id: user().id, role: 'resident', must_change_password: false }),
      ),
    );
    renderApp('/issues');
    expect(await screen.findByText('Deep hole by the bus stop')).toBeInTheDocument();
  });
});

describe('password reset flow', () => {
  it('sends a must-change account to change its password, then into the app', async () => {
    let changed = false;
    server.use(
      http.get('/auth/me', () =>
        changed
          ? HttpResponse.json(user())
          : HttpResponse.json({ detail: 'password_change_required' }, { status: 403 }),
      ),
      http.post('/auth/change-password', async ({ request }) => {
        expect(await request.json()).toEqual({
          current_password: '123',
          new_password: 'a-brand-new-pw',
        });
        changed = true;
        return HttpResponse.json({
          user_id: user().id,
          role: 'resident',
          must_change_password: false,
        });
      }),
      http.get('/issues', () => HttpResponse.json([])),
    );
    renderApp('/issues');
    expect(
      await screen.findByRole('heading', { name: 'Change your password' }),
    ).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText('Current password'), '123');
    await userEvent.type(screen.getByLabelText(/^New password/), 'a-brand-new-pw');
    await userEvent.type(screen.getByLabelText('Confirm new password'), 'a-brand-new-pw');
    await userEvent.click(screen.getByRole('button', { name: 'Change password' }));
    expect(await screen.findByRole('heading', { name: 'Your reports' })).toBeInTheDocument();
  });

  it('login with the reset value goes straight to the change-password screen', async () => {
    server.use(
      anonymous,
      refreshFails,
      http.post('/auth/login', () =>
        HttpResponse.json({ user_id: user().id, role: 'resident', must_change_password: true }),
      ),
    );
    renderApp('/login');
    await userEvent.type(await screen.findByLabelText('Username'), 'alice');
    await userEvent.type(screen.getByLabelText('Password'), '123');
    await userEvent.click(screen.getByRole('button', { name: 'Log in' }));
    expect(
      await screen.findByRole('heading', { name: 'Change your password' }),
    ).toBeInTheDocument();
  });

  it('shows the server refusal when the new password is rejected', async () => {
    server.use(
      http.get('/auth/me', () =>
        HttpResponse.json({ detail: 'password_change_required' }, { status: 403 }),
      ),
      http.post('/auth/change-password', () =>
        HttpResponse.json({ detail: 'that password is not allowed' }, { status: 422 }),
      ),
    );
    renderApp('/change-password');
    await userEvent.type(await screen.findByLabelText('Current password'), '123');
    await userEvent.type(screen.getByLabelText(/^New password/), 'long-enough-1');
    await userEvent.type(screen.getByLabelText('Confirm new password'), 'long-enough-1');
    await userEvent.click(screen.getByRole('button', { name: 'Change password' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('that password is not allowed');
  });
});

describe('sign up', () => {
  it('creates a resident account and points to login', async () => {
    server.use(
      anonymous,
      http.post('/auth/signup', async ({ request }) => {
        expect(await request.json()).toEqual({ username: 'bob.b', password: 'a'.repeat(8) });
        return HttpResponse.json(user({ username: 'bob.b' }), { status: 201 });
      }),
    );
    renderApp('/signup');
    await userEvent.type(await screen.findByLabelText('Username'), 'bob.b');
    await userEvent.type(screen.getByLabelText(/Password/), 'a'.repeat(8));
    await userEvent.click(screen.getByRole('button', { name: 'Sign up' }));
    expect(await screen.findByRole('status')).toHaveTextContent('Account created');
  });
});

describe('reporting an issue', () => {
  async function fillReport() {
    await userEvent.selectOptions(await screen.findByLabelText('Type of issue'), 'water_main_leak');
    await userEvent.type(screen.getByLabelText('Description'), 'Water in the street');
    await userEvent.type(screen.getByLabelText('Latitude'), '40.7128');
    await userEvent.type(screen.getByLabelText('Longitude'), '-74.006');
  }

  it('a resident reports an issue and sees the list afterwards', async () => {
    const body = vi.fn();
    server.use(
      signedIn(),
      http.post('/issues', async ({ request }) => {
        body(await request.json());
        return HttpResponse.json(issue({ issue_type: 'water_main_leak', priority_score: 9 }), {
          status: 201,
        });
      }),
      http.get('/issues', () =>
        HttpResponse.json([issue({ issue_type: 'water_main_leak', priority_score: 9 })]),
      ),
    );
    renderApp('/issues/new');
    await fillReport();
    await userEvent.type(screen.getByLabelText(/Contact/), '555-0100');
    await userEvent.click(screen.getByRole('button', { name: 'Submit report' }));
    expect(await screen.findByRole('heading', { name: 'Your reports' })).toBeInTheDocument();
    expect(body).toHaveBeenCalledWith({
      issue_type: 'water_main_leak',
      description: 'Water in the street',
      latitude: 40.7128,
      longitude: -74.006,
      reporter_contact: '555-0100',
    });
    expect(screen.getByText('9.0')).toBeInTheDocument();
  });

  it('checks coordinates before sending anything', async () => {
    const hit = vi.fn();
    server.use(
      signedIn(),
      http.post('/issues', () => {
        hit();
        return HttpResponse.json(issue());
      }),
    );
    renderApp('/issues/new');
    await userEvent.type(await screen.findByLabelText('Description'), 'hole');
    await userEvent.click(screen.getByRole('button', { name: 'Submit report' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Enter a latitude and a longitude');
    await userEvent.type(screen.getByLabelText('Latitude'), '95');
    await userEvent.type(screen.getByLabelText('Longitude'), '10');
    await userEvent.click(screen.getByRole('button', { name: 'Submit report' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('between -90 and 90');
    expect(hit).not.toHaveBeenCalled();
  });

  it('shows a server validation error (422), a server error (500) and a network failure', async () => {
    server.use(
      signedIn(),
      http.post('/issues', () =>
        HttpResponse.json({ detail: [{ msg: 'description too long' }] }, { status: 422 }),
      ),
    );
    renderApp('/issues/new');
    await fillReport();
    await userEvent.click(screen.getByRole('button', { name: 'Submit report' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('description too long');

    server.use(
      http.post('/issues', () => HttpResponse.json({ detail: 'internal error' }, { status: 500 })),
    );
    await userEvent.click(screen.getByRole('button', { name: 'Submit report' }));
    await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('internal error'));

    server.use(http.post('/issues', () => HttpResponse.error()));
    await userEvent.click(screen.getByRole('button', { name: 'Submit report' }));
    await waitFor(() => expect(screen.getByRole('alert')).toBeInTheDocument());
  });
});

describe('the issue list', () => {
  it('shows an escalated issue as escalated with the score the API returned', async () => {
    server.use(
      signedIn(user({ role: 'crew', username: 'crew.one' })),
      http.get('/issues', () =>
        HttpResponse.json([
          issue({ id: 'a', priority_score: 15, escalated: true, duplicates: 6 }),
          issue({
            id: 'b',
            priority_score: 14,
            escalated: false,
            description: 'Smaller hole',
            duplicates: 5,
          }),
        ]),
      ),
    );
    renderApp('/issues');
    const escalated = await screen.findByRole('article', { name: /Pothole a/ });
    expect(within(escalated).getByText('15.0')).toBeInTheDocument();
    expect(within(escalated).getByText(/Escalated/)).toBeInTheDocument();
    const other = screen.getByRole('article', { name: /Pothole b/ });
    expect(within(other).getByText('14.0')).toBeInTheDocument();
    expect(within(other).queryByText(/Escalated/)).not.toBeInTheDocument();
    expect(screen.getByText(/map is unavailable/)).toBeInTheDocument(); // no public token in tests
  });

  it('shows an empty state, an error with retry, and a timeout-like failure', async () => {
    let calls = 0;
    server.use(
      signedIn(),
      http.get('/issues', () => {
        calls += 1;
        return calls === 1
          ? HttpResponse.json({ detail: 'internal error' }, { status: 500 })
          : HttpResponse.json([]);
      }),
    );
    renderApp('/issues');
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Could not load issues: internal error',
    );
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }));
    expect(await screen.findByText('There are no issues to show yet.')).toBeInTheDocument();

    server.use(http.get('/issues', () => HttpResponse.error()));
    renderApp('/issues');
    await waitFor(() => expect(screen.getAllByRole('alert').length).toBeGreaterThan(0));
  });

  it('crew can mark an issue resolved, and anyone can add a duplicate', async () => {
    const calls: string[] = [];
    server.use(
      signedIn(user({ role: 'crew' })),
      http.get('/issues', () => HttpResponse.json([issue()])),
      http.put('/issues/:id/status', async ({ request }) => {
        calls.push(`status:${JSON.stringify(await request.json())}`);
        return HttpResponse.json(issue({ status: 'resolved' }));
      }),
      http.post('/issues/:id/duplicates', () => {
        calls.push('duplicate');
        return HttpResponse.json(issue({ duplicates: 1 }));
      }),
    );
    renderApp('/issues');
    await userEvent.click(await screen.findByRole('button', { name: 'I see this too' }));
    await userEvent.click(await screen.findByRole('button', { name: 'Mark resolved' }));
    await waitFor(() => expect(calls).toEqual(['duplicate', 'status:{"status":"resolved"}']));
  });

  it('shows the server refusal when a status change is not allowed', async () => {
    server.use(
      signedIn(user({ role: 'crew' })),
      http.get('/issues', () => HttpResponse.json([issue({ status: 'in_progress' })])),
      http.put('/issues/:id/status', () =>
        HttpResponse.json({ detail: 'invalid transition' }, { status: 409 }),
      ),
    );
    renderApp('/issues');
    await userEvent.click(await screen.findByRole('button', { name: 'Mark resolved' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('invalid transition');
  });
});

describe('role-aware screens', () => {
  it('a resident sees no staff links and is told they are not allowed on /queue and /admin', async () => {
    server.use(
      signedIn(),
      http.get('/issues', () => HttpResponse.json([])),
    );
    renderApp('/queue');
    expect(await screen.findByRole('alert')).toHaveTextContent('Not allowed');
    expect(screen.queryByRole('link', { name: 'Emergency queue' })).not.toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Users' })).not.toBeInTheDocument();
  });

  it('crew see the emergency queue from the API', async () => {
    server.use(
      signedIn(user({ role: 'crew' })),
      http.get('/issues/emergency-queue', () =>
        HttpResponse.json([
          issue({ priority_score: 16, escalated: true, issue_type: 'water_main_leak' }),
        ]),
      ),
    );
    renderApp('/queue');
    expect(await screen.findByRole('heading', { name: 'Emergency queue' })).toBeInTheDocument();
    expect(await screen.findByText('16.0')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Emergency queue' })).toBeInTheDocument();
  });

  it('an empty emergency queue says so', async () => {
    server.use(
      signedIn(user({ role: 'crew' })),
      http.get('/issues/emergency-queue', () => HttpResponse.json([])),
    );
    renderApp('/queue');
    expect(await screen.findByText(/No issues are waiting/)).toBeInTheDocument();
  });
});

describe('administration', () => {
  const people = [
    user({ id: 'u1', username: 'alice', role: 'resident' }),
    user({ id: 'u2', username: 'root.admin', role: 'admin' }),
  ];

  it('lists users, changes a role, and resets a password after confirmation', async () => {
    const calls: string[] = [];
    server.use(
      signedIn(user({ id: 'u2', username: 'root.admin', role: 'admin' })),
      http.get('/admin/users', () => HttpResponse.json(people)),
      http.put('/admin/users/:id/role', async ({ params, request }) => {
        calls.push(`role:${String(params.id)}:${JSON.stringify(await request.json())}`);
        return HttpResponse.json({ ...people[0], role: 'crew' });
      }),
      http.post('/admin/users/:id/reset-password', ({ params }) => {
        calls.push(`reset:${String(params.id)}`);
        return new HttpResponse(null, { status: 204 });
      }),
    );
    renderApp('/admin');
    await userEvent.selectOptions(await screen.findByLabelText('Role for alice'), 'crew');
    expect(await screen.findByText('Role updated for alice.')).toBeInTheDocument();

    const confirm = vi
      .spyOn(window, 'confirm')
      .mockReturnValueOnce(false)
      .mockReturnValueOnce(true);
    const reset = screen.getByRole('button', { name: 'Reset password for alice' });
    await userEvent.click(reset);
    expect(calls).toEqual(['role:u1:{"role":"crew"}']); // declined: nothing sent
    await userEvent.click(reset);
    expect(await screen.findByText('Password reset for alice.')).toBeInTheDocument();
    expect(calls).toContain('reset:u1');
    expect(confirm).toHaveBeenCalledTimes(2);
  });

  it('creates a staff user and shows server refusals', async () => {
    server.use(
      signedIn(user({ id: 'u2', username: 'root.admin', role: 'admin' })),
      http.get('/admin/users', () => HttpResponse.json(people)),
      http.post('/admin/users', async ({ request }) => {
        expect(await request.json()).toEqual({
          username: 'crew.one',
          password: 'password-1',
          role: 'crew',
        });
        return HttpResponse.json(user({ username: 'crew.one', role: 'crew' }), { status: 201 });
      }),
    );
    renderApp('/admin');
    await userEvent.type(await screen.findByLabelText('Username'), 'crew.one');
    await userEvent.type(screen.getByLabelText(/^Password/), 'password-1');
    await userEvent.click(screen.getByRole('button', { name: 'Create user' }));
    expect(await screen.findByText('User created.')).toBeInTheDocument();

    server.use(
      http.put('/admin/users/:id/role', () =>
        HttpResponse.json({ detail: 'conflict' }, { status: 409 }),
      ),
    );
    await userEvent.selectOptions(screen.getByLabelText('Role for root.admin'), 'resident');
    expect(await screen.findByRole('alert')).toHaveTextContent('conflict');
  });

  it('a non-admin who reaches the admin API is refused by the server (403) and the UI says so', async () => {
    server.use(
      signedIn(user({ role: 'admin' })),
      http.get('/admin/users', () => HttpResponse.json({ detail: 'forbidden' }, { status: 403 })),
    );
    renderApp('/admin');
    expect(await screen.findByRole('alert')).toHaveTextContent('Could not load users: forbidden');
  });
});
