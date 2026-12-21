"""Standalone DAJIS 2.0 proactive monitoring worker CLI.

Run independently of any browser or API process:
    python -m app.worker
"""

import asyncio
import logging
import signal

from app.services.monitoring_worker import monitoring_loop

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


async def main() -> None:
    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop_event.set)
        except NotImplementedError:
            pass
    await monitoring_loop(stop_event)


if __name__ == "__main__":
    asyncio.run(main())
