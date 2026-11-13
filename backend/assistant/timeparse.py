"""Timezone-aware reminder time parsing.

The planner (LLM) or API clients supply an ISO-8601 ``due_at`` string.
This module is the single place that turns it into a validated,
timezone-aware UTC datetime for storage and scheduling. The scheduler
never receives raw natural-language text — only the output of
:func:`resolve_due_at`.

Naive timestamps (no offset) are interpreted in the reminder's own
timezone (``ASSISTANT_DEFAULT_TIMEZONE`` unless the reminder specifies
one), then converted to UTC for storage. Past times are rejected.
"""

from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def localize_naive(dt: datetime, timezone_name: str) -> datetime:
    """Attach ``timezone_name`` to a naive datetime (no-op if aware)."""
    if dt.tzinfo is not None:
        return dt
    try:
        tz = ZoneInfo(timezone_name)
    except (ZoneInfoNotFoundError, ValueError, KeyError) as exc:
        raise ValueError(f"Unknown timezone: '{timezone_name}'.") from exc
    return dt.replace(tzinfo=tz)


def resolve_due_at(
    value: str | datetime,
    timezone_name: str,
    now: datetime | None = None,
) -> datetime:
    """Validate ``value`` and return an equivalent UTC-aware datetime.

    Raises ``ValueError`` with a user-facing message when the value is
    unparseable, uses an unknown timezone, or lies in the past.
    """
    if isinstance(value, datetime):
        parsed = value
    else:
        text_value = (value or "").strip()
        if not text_value:
            raise ValueError("A reminder time is required.")
        try:
            parsed = datetime.fromisoformat(text_value)
        except ValueError:
            raise ValueError(
                f"Could not understand the time '{text_value}'. "
                "Use an ISO-8601 date and time such as "
                "'2026-11-13T10:00:00+05:30'."
            ) from None

    localized = localize_naive(parsed, timezone_name)
    if localized.tzinfo is None:  # defensive: fromisoformat result
        raise ValueError("Reminder time must be timezone-aware.")

    utc_value = localized.astimezone(timezone.utc)
    reference = now or _utcnow()
    if reference.tzinfo is None:
        reference = reference.replace(tzinfo=timezone.utc)
    if utc_value <= reference:
        raise ValueError(
            "Reminder time must be in the future. "
            f"Got {utc_value.isoformat()}."
        )
    return utc_value
