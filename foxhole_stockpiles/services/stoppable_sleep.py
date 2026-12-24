"""Wait between two polls without delaying a request to stop."""

import asyncio
import time
from collections.abc import Callable
from typing import Final

_STEP_SECONDS: Final[float] = 0.1


async def sleep_while(running: Callable[[], bool], seconds: float) -> None:
    """Wait for a time, or until something else asks to stop.

    Args:
        running (Callable[[], bool]): Whether to go on waiting. Another thread can change
            its answer.
        seconds (float): The time to wait.
    """
    deadline = time.monotonic() + seconds
    while running() and (left := deadline - time.monotonic()) > 0:
        await asyncio.sleep(min(left, _STEP_SECONDS))
