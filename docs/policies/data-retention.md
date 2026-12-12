# Citizen data retention policy

Reporter contact info is retained for 90 days after an issue is marked resolved,
then purged. Photos attached to reports are retained for 2 years for infrastructure
planning, with reporter identity stripped after 90 days.

## Rules as testable statements
- Day 0 is the moment the issue is marked resolved. Unresolved issues keep contact info.
- Reporter contact info is purged once 90 days have passed since day 0.
- Reporter identity is stripped from photo records once 90 days have passed since day 0; the
  photo itself remains.
- Photos are retained for 2 years.

## Account data (decided 2026-12-13, recommended by the assistant on the owner's delegation)
- A user account (username, password hash, role) is kept while it is active.
- An account with no login for 24 months is deleted. Its reports remain, with the author reference
  removed.
- Refresh tokens are purged 7 days after they expire or are revoked.
- Password reset sends nothing to the user, so no email or phone is collected for it.

## Open questions for the policy owner
- What starts the 2-year photo clock: the upload or the resolution?
- Which fields count as "contact info" and "reporter identity"?
