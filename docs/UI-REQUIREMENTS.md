# UI requirements: look, feel and advanced features

Status: **draft for the owner's approval. Nothing in this document is built.** It extends the
working UI in `ui/`, which today has the functional screens (sign-up, login, change password,
issue list, report form, emergency queue, user administration) and **no styling at all**: no
stylesheet, no layout, no design system, no responsive behaviour. Tooling and boundaries are fixed
in [ARCHITECTURE.md](ARCHITECTURE.md#user-interface); this document adds what the UI should look
like and do for each kind of user. Approval is tracked in [TASK.md](../TASK.md) item 49.

This is an application requirement, not part of the harness. [PROJECT.md](../PROJECT.md) lists
"UI visual design and copy" as outside the harness's job; the harness only has to keep these
requirements testable.

Rules that do not change, whatever the design (from [CLAUDE.md](../CLAUDE.md)):
- The UI displays what the API returns. It never computes a priority score, an escalation, a
  retention date or a lock time. Colours, order and labels that depend on those come from API fields.
- Authorization is enforced by the server. Hiding a control is a convenience, never the control.
- No secret in the bundle; only the restricted public map token. No personal data in telemetry.
- Every feature has unit and integration tests ([testing-rules.md](policies/testing-rules.md)).

## Users and what each needs

| User | Goal | What makes the UI good for them |
|---|---|---|
| **Visitor** (not logged in) | Understand CityFix, sign up or log in | Clear explanation, short forms, no anonymous reporting (decided in [SECURITY.md](SECURITY.md)) |
| **Resident** | Report a problem quickly, find out what happened to it | Phone-first, map-first reporting that takes under a minute; plain-language status; no jargon |
| **Crew** | Know what to fix next and record progress, often outdoors on a phone | Priority order at a glance, map and list together, big touch targets, works on a weak connection |
| **Admin** | Manage accounts safely, watch the health of the programme | Safe, confirmed account actions; an audit trail; a few honest numbers |
| **Everyone, including people using assistive technology** | Use all of the above | Keyboard-complete, screen-reader-correct, readable at any size and in dark mode |

## Requirement format
Priority: **M** must, **S** should, **C** could. "API" says whether the feature needs a backend
change first (listed in [Backend changes the UI depends on](#10-backend-changes-the-ui-depends-on)).

## 1. Visual design and design system (all users)

Today's screens are unstyled HTML. The first deliverable is a coherent look, built once and reused.

| ID | Requirement | Pri | API |
|---|---|---|---|
| DS-1 | **Design tokens** in one place: colour (light and dark), type scale, spacing scale, radius, elevation, motion durations. No hard-coded colours or pixel values in components. | M | no |
| DS-2 | **Component library** of reusable, accessible parts: button, link, text input, select, textarea, checkbox, form field with label, hint and error, card, badge, table, tabs, dialog, toast, menu, tooltip, skeleton, empty state, pagination, breadcrumb. Each documented with its states (default, hover, focus, disabled, loading, error). | M | no |
| DS-3 | **App shell**: top bar with brand, role-aware navigation, user menu (account, change password, log out); side navigation on wide screens that collapses to a bottom bar or menu on phones; a skip-to-content link; consistent page headers. | M | no |
| DS-4 | **Priority and status language**: one visual vocabulary for priority, escalation and status, used everywhere. Escalated issues are unmistakable. Colour is never the only signal: every badge also has text and an icon. The tier boundaries are read from the API, not hard-coded (see API-8). | M | yes |
| DS-5 | **Dark mode** following the system setting, with a manual override remembered on the device. Both themes meet the contrast rules in section 7. | S | no |
| DS-6 | **Responsive layout**: designed mobile first and checked at 360, 768 and 1280 px wide. No horizontal scrolling at 360 px; touch targets at least 44 px. | M | no |
| DS-7 | **Feedback patterns**: skeleton loaders instead of bare "Loading"; helpful empty states with a next action; inline form errors tied to fields; toasts for non-blocking results; an error page with a retry and the correlation ID to quote to support. | M | no |
| DS-8 | **Motion** is subtle, never required to understand the page, and removed when the system asks for reduced motion. | S | no |
| DS-9 | **Iconography and imagery**: one icon set, used with text labels (icons alone only where universally understood and given an accessible name). A friendly, calm tone in the copy; plain language at a reading level a general public can follow. | S | no |
| DS-10 | **Map style**: a calm base map; clustered markers when zoomed out; escalated issues visibly distinct; popups that reuse the issue card; a text alternative (the list) always available. | M | no |
| DS-11 | **Branding slot**: logo, name and primary colour are configuration, so the city can supply its own identity without code changes. | C | no |

Library choice is an open decision (see [Open decisions](#open-decisions)): build on an accessible
primitives library with the project's own tokens (recommended), or adopt a full component kit.

## 2. Visitor

| ID | Requirement | Pri | API |
|---|---|---|---|
| VIS-1 | A landing page that says what CityFix is, how reporting works, and offers **Sign up** and **Log in**. No report form for logged-out visitors. | M | no |
| VIS-2 | Sign-up: live username rules, a password field with a show/hide control and a strength hint (length guidance only; the 8-character rule is enforced by the server), clear explanation that accounts are resident accounts. | M | no |
| VIS-3 | Login: remembers the username only if the user ticks a box (never the password); a visible "forgot password? ask an administrator" path; a clear message when the account is locked after the 24-hour limit, without revealing whether a username exists. | M | no |
| VIS-4 | Session expiry handled gracefully: a dialog offers to log in again and returns the user to where they were, without losing a half-typed report. | S | no |

## 3. Resident

| ID | Requirement | Pri | API |
|---|---|---|---|
| RES-1 | **Map-first report flow** in three short steps: where (tap the map, search an address, or use my location; the pin can be dragged), what (type with a short description of each type and an example, free text), details (optional contact, optional photo). A progress indicator and the ability to go back. Coordinates are never typed unless the user chooses to. | M | partial (API-1) |
| RES-2 | **Address search** through the backend's geocoding gateway, so the server-side Mapbox key stays on the server. Results appear as the user types, with keyboard selection. | S | yes (API-2) |
| RES-3 | **"Already reported?"**: after choosing a place and a type, show open issues of the same type nearby, and let the user add themselves to one ("I see this too") instead of filing a new one. The server decides what counts as nearby. | M | yes (API-3) |
| RES-4 | **Photo attachment** (one to three photos) with preview and removal, a size and type limit shown before upload, and a note on how long photos are kept. Needs the retention decision for photos ([data-retention.md](policies/data-retention.md)). | S | yes (API-6) |
| RES-5 | **My reports**: cards and a map, with filters (status), sorting limited to what the API offers, and a status **timeline** on each issue (reported, in progress, resolved, with times). | M | yes (API-4, API-5) |
| RES-6 | **Plain-language status**: "Waiting to be looked at", "A crew is working on it", "Fixed". The API's status values are mapped to these words in one place. | M | no |
| RES-7 | **Notifications**: an in-app notification centre (bell with a count) for status changes on my reports. No email or phone is collected, so there is no outbound channel; the UI polls or subscribes and respects the user's "mark as read". | S | yes (API-7) |
| RES-8 | **Privacy cues**: next to the contact field, say who sees it (city staff) and when it is removed (90 days after resolution); show it masked in lists. | M | no |
| RES-9 | **Account page**: change password, see account role, log out of this device. | S | no |
| RES-10 | **Draft protection**: an unsent report is kept on the device (never contact details or photos) so a dropped connection does not lose the text. | S | no |

## 4. Crew

| ID | Requirement | Pri | API |
|---|---|---|---|
| CRW-1 | **Workbench**: a split view of the priority queue (list) and the map, kept in sync (selecting one highlights the other). The order is the API's order; the UI never re-ranks. | M | partial (API-4) |
| CRW-2 | **Emergency queue banner**: the number of escalated issues waiting is visible on every crew page, with the age of the oldest one from the API, and links straight to the queue. Visual urgency grows with the age tiers supplied by the API. | M | yes (API-8) |
| CRW-3 | **Filters and saved views**: type, status, escalated only, area (map bounds), age. Filters live in the URL so a view can be shared and bookmarked; a user can save named views on this device. | M | yes (API-4) |
| CRW-4 | **Issue detail page** with the map, all fields, the status timeline, duplicates count, reporter contact (crew and admin only), photos, and a history of who changed what and when. | M | yes (API-5) |
| CRW-5 | **Fast status updates** with large buttons, optimistic update with rollback and a visible error if the server refuses (for example an invalid transition). | M | no |
| CRW-6 | **Bulk actions**: select several issues and mark them in progress or resolved, with a confirmation that lists what will change and a result summary naming any that failed. | S | yes (API-9) |
| CRW-7 | **Keyboard shortcuts** for desk use (move through the list, open, change status, focus search), discoverable from a help dialog, and never conflicting with screen-reader keys. | C | no |
| CRW-8 | **Field mode**: works on a weak connection (cached last list, clear "offline" banner, queued status updates that are sent when the connection returns and shown as pending), and a one-tap "open in my maps app" for an issue's location. | S | no |
| CRW-9 | **Assignment** ("I'm on it", who is on which issue) is a new concept in the domain. It is a decision for the owner before anything is built (see [Open decisions](#open-decisions)). | C | yes |

## 5. Admin

| ID | Requirement | Pri | API |
|---|---|---|---|
| ADM-1 | **User management table**: search by username, filter by role and by "must change password" or "locked", sortable, paginated. | M | yes (API-10) |
| ADM-2 | **Safe account actions**: role change and password reset open a confirmation dialog that states the consequence in words (for example "Alice will be logged out everywhere and must choose a new password within 24 hours"); the actor and target are recorded server-side. An admin cannot reset their own password; the control is disabled with the reason shown. | M | no |
| ADM-3 | **Reset countdown**: for a must-change account, show the time left before the 24-hour lock, from the API's timestamp. Locked accounts are listed with a one-click "reset again". | M | yes (API-10) |
| ADM-4 | **Audit log viewer**: role changes, resets, locks and rejected privileged sign-ups, with actor, target (as an ID resolved to a username only for admins), time and outcome; filterable and exportable as CSV. | S | yes (API-11) |
| ADM-5 | **Programme overview**: a small set of honest numbers from the API: issues by status and type, escalations this week, median time to resolve, retention purge last run and result. No numbers the UI calculates from business rules. | S | yes (API-12) |
| ADM-6 | **Create user** with a role chooser and the same password guidance as sign-up; the new account's password is the one entered, and the admin is told to share it out of band. | M | no |
| ADM-7 | **Data-retention status**: show whether the last purge succeeded and when the next is due, with a link to the policy. | C | yes (API-12) |

## 6. Shared features (all logged-in users)

| ID | Requirement | Pri | API |
|---|---|---|---|
| ALL-1 | **Global search** over the user's own visible issues (by text, type, address); admins also search users. | S | yes (API-4) |
| ALL-2 | **Pagination or incremental loading** on every list, with the total count and a stable position when returning from a detail page. | M | yes (API-4) |
| ALL-3 | **Deep links**: every screen, filter and issue has a URL that works when pasted into a new tab (after login, the user lands where the link pointed). | M | no |
| ALL-4 | **Language**: all text goes through one translation layer from the start, English first; a second language is an open decision. Dates, times and numbers use the user's locale. | S | no |
| ALL-5 | **Installable web app** (PWA): app icon, standalone display and an offline page. Offline editing is limited to the draft and queued-status features above. | C | no |
| ALL-6 | **Help and about**: short help for each role, who to contact, the privacy statement and the data-retention summary in plain words. | S | no |
| ALL-7 | **Print and share**: an issue detail page prints cleanly and has a copy-link action. | C | no |

## 7. Accessibility (all users) — a hard requirement

Target: **WCAG 2.2 level AA** on every screen.

| ID | Requirement | Pri |
|---|---|---|
| A11Y-1 | Everything works with a keyboard alone, in a logical order, with a visible focus indicator at least as strong as the AA focus rules; no keyboard traps; dialogs trap focus while open and return it on close. | M |
| A11Y-2 | Correct semantics: landmarks, one `h1` per page, labelled controls, tables with headers, live regions for toasts, loading and form errors (errors are announced and linked to their field). | M |
| A11Y-3 | Contrast: text at least 4.5:1 and large text and interface parts at least 3:1, in both themes. Meaning is never carried by colour alone. | M |
| A11Y-4 | Text resizes to 200% and reflows at 320 px width without loss; no fixed heights that clip text; line length and spacing stay readable. | M |
| A11Y-5 | The map has a complete non-map equivalent (the list) and map controls are keyboard-operable with accessible names. | M |
| A11Y-6 | Respect system settings: reduced motion, dark mode, increased contrast where the platform offers it. | S |
| A11Y-7 | Plain-language errors that say what happened and what to do; no timeouts that cannot be extended without warning. | M |

## 8. Performance, resilience and quality

| ID | Requirement | Pri |
|---|---|---|
| PERF-1 | Initial JavaScript at most **250 KB gzipped** for the first screen; the map library and rarely used screens load on demand. (Today's bundle is about 87 KB gzipped without the map.) | M |
| PERF-2 | On a mid-range phone on a throttled "fast 4G" profile: Largest Contentful Paint under 2.5 s, Interaction to Next Paint under 200 ms, Cumulative Layout Shift under 0.1. These are the same vitals the UI already reports ([MONITORING.md](MONITORING.md)). | M |
| PERF-3 | Lists are virtualised or paginated so 1,000 issues stay smooth; images are lazy-loaded with fixed dimensions. | S |
| PERF-4 | Every network failure has a designed state: retry, offline notice, and no data loss in forms. | M |
| PERF-5 | Supported browsers: the last two major versions of Chrome, Edge, Firefox and Safari, and iOS Safari and Android Chrome. | M |
| PERF-6 | Error and performance reporting continue to carry names and numbers only, plus new UX measures (route load time, map load failures, report-flow abandonment step) without personal data ([MONITORING.md](MONITORING.md)). | M |

## 9. Security and privacy additions
These extend [SECURITY.md](SECURITY.md#user-interface-typescript--react); they apply when the
features above are built.
- A strict **Content-Security-Policy** served with the UI: no inline scripts, connections only to the
  API and the map provider, images only from the API's photo origin. Inline styles are avoided so
  the policy can stay strict.
- **Uploads** (RES-4): server-side type allow-list by content, not by file name; size limit; image
  re-encoding that **strips EXIF data (including GPS)**; random file names; no public listing of
  the storage location; the storage and its retention follow the data-retention policy.
- **Contact info** is never shown to other residents, is masked in lists and shown in full only on
  the detail page for crew, admin and the owner; it never appears in a URL, a toast or telemetry.
- **Notifications** and the audit log hold IDs and event types, not usernames or contact info, in
  anything stored for longer than the account.
- Destructive or privileged actions (role change, reset, bulk status change) always use a
  confirmation dialog and the CSRF-protected API calls already in place.
- Dependencies for the new features are reviewed and pinned; no analytics or font service loaded
  from a third party (self-hosted fonts and icons).

## 10. Backend changes the UI depends on
The UI cannot do these on its own, and several of them are domain or policy decisions. Each is a
change to `cityfix/` with unit and integration tests, and each regenerates `ui/openapi.json`.

| ID | Change | Needed by |
|---|---|---|
| API-1 | Report endpoint accepts a coordinate chosen on the map (already true) and returns the geocoded address (already true); optional photo IDs once API-6 exists | RES-1 |
| API-2 | `GET /geocode/search?q=` through the Mapbox gateway port, authenticated and rate limited, never returning the server key | RES-2 |
| API-3 | `GET /issues/nearby?lat=&lng=&type=` using PostGIS `ST_DWithin`, with the radius a server setting; returns only what the caller may see | RES-3 |
| API-4 | `GET /issues` gains filters (status, type, escalated, bounding box, text), a stable sort chosen from a fixed list, and pagination with a total count | RES-5, CRW-1, CRW-3, ALL-1, ALL-2 |
| API-5 | `GET /issues/{id}/history`: status changes with time and actor ID (actor name only for staff) | RES-5, CRW-4 |
| API-6 | Photo upload and retrieval with the safeguards in section 9, and the retention rules (kept 2 years, identity stripped after 90 days) | RES-4 |
| API-7 | `GET /me/notifications` and mark-as-read, generated from status changes on the user's reports | RES-7 |
| API-8 | The API returns the urgency tiers (for example the age thresholds) and the age of each escalated issue, so the UI colours by fields it was given | DS-4, CRW-2 |
| API-9 | `POST /issues/status` for several issues with a per-issue result | CRW-6 |
| API-10 | `GET /admin/users` gains search, filters, pagination, and per-user `reset_at` and `locked` fields | ADM-1, ADM-3 |
| API-11 | `GET /admin/audit` over the audit events that today are only emitted as log events (they need to be stored, with a retention rule) | ADM-4 |
| API-12 | `GET /admin/overview` with the programme numbers and the last purge result | ADM-5, ADM-7 |

Each of API-5, API-7 and API-11 stores new data, so each needs an entry in
[data-retention.md](policies/data-retention.md) before it is built (see the open questions there).

## 11. Delivery order
Phases keep the app working at every step; each ends with the checks in
[Acceptance and tests](#12-acceptance-and-tests).

| Phase | Content | Needs |
|---|---|---|
| 1. Foundation | DS-1 to DS-9, A11Y baseline on the existing screens, responsive restyle, visitor pages (VIS), skeletons and empty states | owner decisions on library and branding |
| 2. Resident core | RES-1, RES-3, RES-5, RES-6, RES-8, ALL-2, ALL-3 | API-3, API-4, API-5 |
| 3. Crew workbench | CRW-1 to CRW-5, DS-10, DS-4 | API-4, API-5, API-8 |
| 4. Admin console | ADM-1 to ADM-3, ADM-6, then ADM-4, ADM-5 | API-10, API-11, API-12 |
| 5. Extras | RES-4 photos, RES-7 notifications, CRW-6 bulk, CRW-8 field mode, ALL-5 PWA, CRW-7 shortcuts, language | decisions below, API-6, API-7, API-9 |

## 12. Acceptance and tests
Added to [testing-rules.md](policies/testing-rules.md#ui-quality-gates-target-rules) as targets.
- **Unit and integration** tests for every feature, as for the rest of the UI (React Testing
  Library, MSW, nothing inside `ui/` mocked).
- **Accessibility**: an automated axe check on every screen in light and dark mode fails the build
  on any violation, plus keyboard-only end-to-end flows for the main journeys (sign up, report,
  triage and update, reset a password).
- **Browser end to end** with Playwright for the five journeys above, run against the real API
  and database in CI.
- **Visual regression**: Playwright screenshots of each screen at 360, 768 and 1280 px in both
  themes; changes need an explicit approval.
- **Performance budgets** in CI: bundle size (PERF-1) and Lighthouse-style vitals (PERF-2) fail the
  build when exceeded.
- **No business logic in the UI** keeps its tests: fixtures where the displayed score disagrees
  with the formula must still show the API's value.

## Open decisions
Needs the owner (tracked in [TASK.md](../TASK.md) item 50). Where there is a recommendation it is
only a proposal.

| Topic | Question | Proposal |
|---|---|---|
| Component library | Own components on accessible primitives, or a full component kit? | Own components on accessible unstyled primitives plus the design tokens, for control over look and a small bundle |
| Brand | Name, logo, colours, tone, fonts (self-hosted) | Neutral civic palette until the city supplies its own (DS-11) |
| Photos | Where stored (object storage), maximum size and count, and what starts the 2-year clock | Object storage private to the API, 5 MB and 3 photos, clock from upload (also an open question in data-retention.md) |
| Notifications | In-app only (no contact data is collected), or collect an optional email | In-app only |
| Assignment | Do crews claim or get assigned issues? Who sees who is on what? | Not in the first release; revisit after the crew workbench is in use |
| Languages | Which languages besides English? | English first with the translation layer in place; add Spanish if the city asks |
| Offline scope | How much must work offline for crews in the field? | Cached list, draft protection, queued status updates only |
| Hosting | Static assets behind the API's load balancer, or a CDN (same as TASK.md item 13) | Same origin as the API so the HttpOnly cookies keep working |
| Analytics | Any product analytics beyond error and performance reporting? | None; keep to the existing no-personal-data reporting |
