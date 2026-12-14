"""Single source of "now" for business timestamps.

Production uses the wall clock. Offline demo mode installs a pinned business clock (an anchor
date that advances with real elapsed time) so records, runs and history line up with the bundled
invoices on every replay. Polling and timers are unaffected: they keep using real time.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime

_source: Callable[[], datetime] | None = None


def utc_now() -> datetime:
    """Return the current business time as an aware UTC datetime."""

    if _source is None:
        return datetime.now(UTC)
    return _source()


def set_clock_source(source: Callable[[], datetime] | None) -> None:
    """Install (or, with ``None``, remove) the business clock source."""

    global _source
    _source = source
