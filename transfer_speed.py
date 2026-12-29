"""Optional transfer scheduling. Set MEHER_FAST_TRANSFERS=0 for original behaviour."""
import asyncio
import os
import time
from functools import wraps


ENABLED = os.getenv("MEHER_FAST_TRANSFERS", "1").lower() not in {"0", "false", "off", "no"}
CLIENT_OPTIONS = {"max_concurrent_transmissions": 2} if ENABLED else {}


def background_progress(report):
    """Keep at most one Telegram edit in flight per status, retaining the latest update."""
    if not ENABLED:
        return report

    active = {}
    latest = {}

    async def send(key, message):
        try:
            while key in latest:
                current, total, stage = latest.pop(key)
                # A batch can reuse the input message for the next file.
                if id(message.status_msg) != key:
                    return
                await report(current, total, message, stage)
        finally:
            latest.pop(key, None)
            active.pop(key, None)

    @wraps(report)
    async def schedule(current, total, message, stage):
        if not total or (stage == message.stage and time.monotonic() < message.next_update):
            return
        key = id(message.status_msg)
        latest[key] = (current, total, stage)
        if key not in active:
            active[key] = asyncio.create_task(send(key, message))

    return schedule
