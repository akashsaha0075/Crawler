"""
browser.py - Playwright browser automation.
Renders JS, handles stealth, scrolling, and full page capture.
"""

import asyncio
import logging
from typing import Optional

from playwright.async_api import async_playwright, Page, Browser, BrowserContext

from uni_scraper.config import CONFIG

logger = logging.getLogger(__name__)


class BrowserManager:
    """Manages headless Chromium lifecycle via Playwright."""

    def __init__(self, config: Optional[dict] = None):
        self.config = config or CONFIG
        self._pw = None
        self._browser: Optional[Browser] = None
        self._ctx: Optional[BrowserContext] = None

    async def __aenter__(self):
        await self.start()
        return self

    async def __aexit__(self, *exc):
        await self.close()

    # ── lifecycle ──────────────────────────────────────────────────────

    async def start(self):
        """Launch browser + context with stealth."""
        self._pw = await async_playwright().start()
        self._browser = await self._pw.chromium.launch(
            headless=self.config.get("headless", True),
            args=[
                "--disable-blink-features=AutomationControlled",
                "--no-sandbox",
                "--disable-dev-shm-usage",
            ],
        )
        self._ctx = await self._browser.new_context(
            user_agent=self.config.get("user_agent"),
            viewport={"width": 1920, "height": 1080},
            java_script_enabled=True,
        )

        if self.config.get("use_stealth", True):
            await self._apply_stealth()

        logger.info("Browser launched.")

    async def _apply_stealth(self):
        try:
            from playwright_stealth import stealth_async
            page = await self._ctx.new_page()
            await stealth_async(page)
            await page.close()
            logger.info("Stealth mode active.")
        except ImportError:
            logger.warning("playwright-stealth not installed — stealth disabled.")
        except Exception as e:
            logger.warning(f"Stealth setup failed (non-critical): {e}")

    async def close(self):
        if self._ctx:
            await self._ctx.close()
        if self._browser:
            await self._browser.close()
        if self._pw:
            await self._pw.stop()
        logger.info("Browser closed.")

    # ── page fetching ──────────────────────────────────────────────────

    async def fetch_page(self, url: str) -> dict:
        """
        Navigate to *url*, wait for JS rendering, scroll for lazy content,
        and return the fully rendered HTML.

        Returns dict with keys: html, title, final_url, status_code
        """
        page = await self._ctx.new_page()
        result = {"html": "", "title": "", "final_url": url, "status_code": None}

        try:
            timeout = self.config.get("timeout", 30000)
            resp = await page.goto(url, wait_until="networkidle", timeout=timeout)
            result["status_code"] = resp.status if resp else None
            result["final_url"] = page.url

            await page.wait_for_load_state("networkidle", timeout=timeout)

            if self.config.get("scroll_to_bottom", True):
                await self._scroll(page)

            result["html"] = await page.content()
            result["title"] = await page.title()
            logger.info(f"Fetched {url}  (status {result['status_code']})")

        except Exception as e:
            logger.error(f"Fetch error for {url}: {e}")
            try:
                result["html"] = await page.content()
                result["title"] = await page.title()
            except Exception:
                pass
        finally:
            await page.close()

        return result

    async def _scroll(self, page: Page):
        """Incremental scroll to trigger lazy-loaded sections."""
        steps = self.config.get("scroll_steps", 5)
        pause = self.config.get("scroll_pause", 1.0)
        for i in range(1, steps + 1):
            await page.evaluate(
                f"window.scrollTo(0, document.body.scrollHeight * {i / steps})"
            )
            await asyncio.sleep(pause)
        await page.evaluate("window.scrollTo(0, 0)")
