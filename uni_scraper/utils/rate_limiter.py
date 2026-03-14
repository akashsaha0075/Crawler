"""
rate_limiter.py - Prevents IP blocking with smart delays.
"""

import asyncio
import time
import logging

from uni_scraper.config import CONFIG

logger = logging.getLogger(__name__)


class RateLimiter:
    def __init__(self, config: dict = None):
        self.delay = (config or CONFIG).get("request_delay", 2)
        self._last = 0

    async def wait(self):
        elapsed = time.time() - self._last
        if elapsed < self.delay:
            await asyncio.sleep(self.delay - elapsed)
        self._last = time.time()
