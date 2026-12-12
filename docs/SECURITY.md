# Security and secrets

## Rules
1. No credential reaches a committed file. Keys, tokens, passwords and certificates are read from
   the environment at runtime.
2. `MAPBOX_API_KEY` is read from the environment only, in one place (the infrastructure layer).
3. No key in a Dockerfile, compose file or ECS task definition: no secret `ENV`, `ARG` or
   `environment` value. Task definitions reference secrets by name; values live in the platform's
   secret store.
4. Local development uses **sandbox** credentials. Production keys never appear on a laptop.
5. Reporter PII follows [data-retention.md](policies/data-retention.md).

## Authentication and passwords
Requirements (decided by the owner)
- Users **sign up with a username and password, log in, and log out**.
- Authentication uses **JWT**.
- A password is **at least 8 characters**.
- **Roles are required**: what a user may do depends on their role. The role is **selected when
  the user is created**.
- **Password reset is required**. A reset sets the password to the **standard value `123`**.

Layer ownership is in [ARCHITECTURE.md](ARCHITECTURE.md#authentication).

### Password rules
1. Minimum length is 8 characters for every password a user chooses (sign-up and change). There is
   no short maximum that truncates passwords; a generous upper bound (for example 128) only
   protects the hasher. Other rules (character classes, breached-password check) are not required
   unless added here. The only exception is the standard reset value (see Password reset), which
   is never accepted as a user-chosen password.
2. Passwords are never stored, logged, returned in a response or put in a URL in plaintext. Only a
   salted hash from a slow password-hashing function is stored (proposal: Argon2id). No homemade
   cryptography.
3. Usernames are unique. Login failures return one generic message, so the response does not
   reveal whether the username exists.
4. Login, sign-up and password-reset requests are rate limited to slow guessing and automated abuse.
5. Credentials are transported over HTTPS only.
6. No default or test accounts with real passwords are committed. Test accounts use throwaway
   values created inside the test.

### JWT rules
1. The signing key (or key pair) is a secret. It is read from the environment, never committed, never
   in the image or the UI, and never logged. See the rules at the top of this file.
2. Only a strong signing algorithm is accepted, fixed in configuration. The `none` algorithm and
   algorithm choice from the token header are rejected.
3. Every token carries an expiry (`exp`), an issuer and audience, and the user's role. The server
   validates all of them on every request.
4. **Lifetimes (chosen 2026-12-13 on the owner's delegation; change here if needed):** access
   token 15 minutes, refresh token 7 days. Signing: HS256 with a 256-bit key from the environment
   while only this service verifies tokens (switch to an asymmetric algorithm if another service
   must verify). Tokens carry a `kid`; the key is rotated every 90 days and the previous key is
   accepted for the refresh-token lifetime.
5. **Logout must work although JWTs are stateless (chosen).** Refresh tokens are random, stored
   server side only as a hash, rotated on every use, and revoked on logout, on password reset and on
   password change. Reuse of a rotated refresh token revokes the whole family. Access tokens expire
   within 15 minutes and are not individually revoked. Logout is not only a browser-side delete.
6. Token storage in the browser: an `HttpOnly`, `Secure`, `SameSite` cookie, not `localStorage`.
   Cookie-based requests that change state are protected against cross-site request forgery.
7. The role in a token is a convenience for fast checks. Authorization is enforced on the server
   for every protected route, never only in the UI.
8. Tokens, hashes and signing keys never appear in logs, metrics labels, traces or error responses.

### Roles
- Roles are required and enforced on the server by a dependency on every protected route.
- Roles (chosen): **resident** (reports issues, sees their own reports), **crew** (sees the priority
  queue, updates issue status) and **admin** (manages users, including password resets).
- **Owner decision: the role is selected when the user is created, with a restriction.** Self
  sign-up offers **`resident` only**. The `crew` and `admin` roles are assigned by an existing
  `admin`, who can create a user with that role or change a user's role. The server rejects a
  sign-up that asks for `crew` or `admin`, and rejects undefined roles.
- The first `admin` is created by a one-off setup step that reads its credentials from the
  environment. No default or committed admin account exists.
- Invite codes for `crew` were considered and are not adopted.
- Every role change is logged as an audit event (actor and target user ID, old and new role).
- An unauthenticated request gets 401; an authenticated user without the needed role gets 403.

### Password reset
- Required. **Owner decision: a reset sets the user's password to the standard value `123`.** No
  link or code is sent, so no email or phone is collected.
- The standard value is defined in one place, is not a credential, and is the only password
  allowed to be shorter than 8 characters. It is never accepted as a user-chosen password.
- After a reset the account is marked **must change password**. Logging in with `123` succeeds only
  for a limited token that can call change-password and nothing else. The user must then set a
  new password of at least 8 characters before anything else works. Until then, other routes
  return 403.
- A reset revokes the user's refresh tokens and sessions, and is rate limited.
- Reset events are logged without the username or the value (see [MONITORING.md](MONITORING.md)).
- **Owner decision: only an `admin` can reset a password**, acting on a named user. There is no
  unauthenticated "forgot password" action, so a visitor cannot trigger a reset. A user who forgot
  their password asks an admin, who resets it to `123`; the user then logs in and must change it.
- An admin cannot reset their own password this way, and a reset by an admin is an audit event
  (actor and target user ID).
- **Remaining risk:** until the user changes it, the account has the publicly known password
  `123`, so anyone who knows the username can log in first and set their own password. Keep the
  window short: the admin should reset only when the user is ready to log in. **An account still
  marked must-change 24 hours after the reset is locked** (logins refused, including with `123`)
  until an admin resets it again. The 24-hour limit is measured from the reset time, is
  configurable in one place, and the lock is an audit event.

### Decisions taken on 2026-12-13
| Topic | Decision | By |
|---|---|---|
| Authentication | JWT | Owner |
| Password | At least 8 characters | Owner |
| Roles | Required, selected at user creation; resident, crew, admin. Self sign-up offers resident only; crew and admin are assigned by an admin | Owner (selection and restriction); assistant (role list) |
| Password reset | Admin-only. Sets the password to the standard value `123`, then forces a change. The owner reviewed the option of a random temporary password and chose to keep `123` | Owner |
| Token lifetimes, algorithm, rotation, logout | Section "JWT rules" | Assistant, on the owner's delegation |
| Anonymous reporting | **Not allowed.** Reporting an issue requires login, which gives ownership of reports and a basis for rate limiting | Assistant, on the owner's delegation |
| Account retention | An account is kept while it is active. After 24 months without login it is deleted; its reports stay with the author reference removed. Refresh tokens are purged 7 days after they expire or are revoked | Assistant, on the owner's delegation |
| Must-change time limit | 24 hours from the reset, then the account is locked until an admin resets it again | Owner |

### Open decisions
None for authentication at this time. The platform lead's approval is tracked in TASK.md item 33.

## Logs, metrics and traces
- Observability data must not contain reporter contact info or identity, credentials, tokens or
  `MAPBOX_API_KEY` ([MONITORING.md](MONITORING.md)). Logs are not an exempt copy of personal data.
- The log store's retention must not exceed what [data-retention.md](policies/data-retention.md)
  allows for any personal data that could end up in it.
- Telemetry endpoints and their credentials come from the environment, not from files.

## User interface (TypeScript + React)
- Everything bundled into the UI is public. A key placed in UI source, in a build-time variable or
  in a committed config file is a leaked key.
- The browser may only receive a restricted public map token (restricted to CityFix's domains and
  to map display). The server-side `MAPBOX_API_KEY` stays in the backend environment.
- The UI authenticates to the API; it holds no service credentials.
- **Planned additions (draft, with the features in [UI-REQUIREMENTS.md](UI-REQUIREMENTS.md#9-security-and-privacy-additions)):**
  a strict Content-Security-Policy with no inline scripts; photo uploads checked by content type
  and size, re-encoded with EXIF and GPS data stripped, stored privately with random names; contact
  info masked in lists and never placed in a URL, toast or telemetry; confirmation dialogs for
  privileged actions; self-hosted fonts and icons and no third-party analytics.

### Map token (decided 2026-12-13)
Chosen by the assistant on the owner's delegation.
- The UI uses Mapbox GL JS with a **separate public token** (`pk.` prefix), distinct from the
  server-side `MAPBOX_API_KEY` (`sk.`), which only the backend gateway uses.
- Token scopes are read-only for styles, fonts and tiles. Nothing that creates, edits or deletes.
- The token is restricted by URL to the CityFix domain for that environment (and `localhost` for
  the development token).
- One token per environment (development, staging, production), so a leak or a rotation affects
  one environment.
- It reaches the UI as the build-time variable `VITE_MAPBOX_PUBLIC_TOKEN`. The value is **not
  committed** even though it is public: it stays out of the repository so it can be rotated and
  so secret scanning stays strict. It is set in the CI/CD environment for each deploy, and locally
  from `.env` (placeholder in `.env.example`). Local development uses a personal sandbox token.
- The UI never reads `MAPBOX_API_KEY`, and a CI check fails if that name appears in `ui/`.
- Geocoding and any call that needs the secret key go through the backend gateway.

## Local environment flow
- `.env.example` is committed and holds placeholders only.
- `.env` is copied from it, is gitignored, and is never committed. Variables are exported into the
  shell; the project does not auto-load `.env`.
- `CLAUDE.local.md` and `.claude/settings.local.json` are gitignored for personal notes and
  settings. They must not hold production credentials either.
- `.gitignore` also covers `.env.*` (except `.env.example`), `*.pem`, `*.key`, `secrets*`,
  `credentials*`.

## What the harness covers
| Layer of defence | Covers | Does not cover |
|---|---|---|
| PreToolUse hook (`Edit\|Write\|Bash`) | Claude editing or creating a file whose path looks secret, and Bash commands that write to such a path | Obfuscated shell writes (variables, encoding, scripts); a secret placed in a file with an innocent name; reading secret files; humans |
| `.gitignore` | Accidental `git add` of the usual secret files | Secrets pasted into tracked files |
| `cityfix-issue-reviewer` | Keys set in Dockerfile, compose or ECS task definitions | Anything it is not asked to review |
| CI secret scan (gitleaks, full history) | Secrets that reach a commit by any route | Secrets that never reach git; patterns gitleaks does not know |
| CLAUDE.md "Do not" list | Intent shared with every session | Enforcement by itself |

## Secret scanning in CI
The CI workflow (`.github/workflows/ci.yml`, job `secret-scan`) runs gitleaks over the full git
history on every pull request and push to `main`, so it backstops the hook's known gaps. It only
works once the workflow is enabled in GitHub; a local pre-commit scan is still worth adding.
Findings are fixed by rotating the key first (see "If a key leaks").

## If a key leaks
1. Revoke and rotate the key at the provider first.
2. Remove it from the working tree and git history (history rewrite is a team decision).
3. Add the incident and its control to [PLAN.md](../PLAN.md) and a verifiable line to
   [TASK.md](../TASK.md).
