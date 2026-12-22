"""Collect content events at the transport boundary during evaluator tests."""

from unittest.mock import patch

from app.domains.integrations import content_integrity


def event_collector(session):
    """Hand off events to the local test session without using the real spool."""
    async def receive(event):
        await content_integrity.append_event(session, event)
        return True

    return receive


async def collect_content_event(session, operation, *args, **kwargs):
    """Collect only within the operation under test."""
    with patch.object(content_integrity, "enqueue_event", event_collector(session)):
        return await operation(*args, **kwargs)
