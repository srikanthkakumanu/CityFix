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
- New data the proposed UI features would store ([UI-REQUIREMENTS.md](../UI-REQUIREMENTS.md)); each
  needs a rule before it is built:
  - **Issue history** (who changed the status and when): how long is it kept, and is the actor
    kept after the account is deleted (proposal: keep the event, drop the actor reference)?
  - **Notifications** to residents: proposal is to purge 30 days after they are read or 90 days
    after they are created.
  - **Audit log** of role changes, resets and locks: how long (a security record, so likely longer
    than 90 days), and who may read it?
  - **Uploaded photos**: the 2-year rule already exists; the open question above (upload or
    resolution) must be answered first, and EXIF and GPS data must be stripped on upload.
