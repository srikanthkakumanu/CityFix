"""Retention rules (docs/policies/data-retention.md), as pure functions of time."""

from datetime import datetime, timedelta

CONTACT_RETENTION = timedelta(days=90)
PHOTO_IDENTITY_RETENTION = timedelta(days=90)
PHOTO_RETENTION = timedelta(days=730)
INACTIVE_ACCOUNT_RETENTION = timedelta(days=730)  # 24 months, rounded to 2 x 365 days
REFRESH_TOKEN_GRACE = timedelta(days=7)


def contact_purge_due(resolved_at: datetime | None, now: datetime) -> bool:
    """Day 0 is resolution; unresolved issues keep contact info."""
    return resolved_at is not None and now - resolved_at >= CONTACT_RETENTION


def photo_identity_strip_due(resolved_at: datetime | None, now: datetime) -> bool:
    return resolved_at is not None and now - resolved_at >= PHOTO_IDENTITY_RETENTION


def account_inactive(last_login_or_created: datetime, now: datetime) -> bool:
    return now - last_login_or_created >= INACTIVE_ACCOUNT_RETENTION
