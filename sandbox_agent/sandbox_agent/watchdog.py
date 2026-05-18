import asyncio
import os
import time
import logging

logger = logging.getLogger(__name__)

_last_activity: float = time.monotonic()
_TIMEOUT = int(os.environ.get("SANDBOX_TIMEOUT_SECONDS", "1800"))


def touch() -> None:
    global _last_activity
    _last_activity = time.monotonic()


async def watchdog_loop() -> None:
    logger.info("watchdog started, timeout=%ds", _TIMEOUT)
    while True:
        await asyncio.sleep(60)
        elapsed = time.monotonic() - _last_activity
        if elapsed > _TIMEOUT:
            logger.info("watchdog: no activity for %ds, exiting", int(elapsed))
            import sys
            sys.exit(0)
