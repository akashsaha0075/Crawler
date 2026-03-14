"""
uni_scraper v2.0 — Focused Crawler + Structured Extraction

Give it ANY university URL + optional program hint.
It auto-discovers admission pages, scrapes them, and merges
everything into one clean structured JSON.

Outputs:
  1. raw_<domain>.txt         → concatenated text from all relevant pages
  2. structured_<domain>.json → clean merged JSON

Usage:
    from uni_scraper import scrape_university_sync

    # Auto-discover from homepage
    raw, data = scrape_university_sync("https://www.mit.edu", program="graduate")

    # Or give a specific page (skips crawling, scrapes just that page)
    raw, data = scrape_university_sync(
        "https://admission.asu.edu/apply/first-year/admission",
        program="first-year",
        crawl=False,
    )
"""

import asyncio
import json
import os
import logging
from datetime import datetime, timezone
from typing import Optional, Tuple

from uni_scraper.config import CONFIG
from uni_scraper.core.browser import BrowserManager
from uni_scraper.core.parser import HTMLParser
from uni_scraper.core.crawler import FocusedCrawler
from uni_scraper.core.extractor import extract_structured_data
from uni_scraper.core.merger import merge_extractions
from uni_scraper.utils.cleaner import clean_text, remove_boilerplate
from uni_scraper.utils.url_helper import is_valid_url, get_domain

__version__ = "2.0.0"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


async def scrape_university(
    url: str,
    program: str = "",
    config: Optional[dict] = None,
    save_files: bool = True,
    crawl: bool = True,
) -> Tuple[str, dict]:
    """
    Scrape a university for admission requirements.

    Args:
        url:        Any page on the university site (homepage works)
        program:    Hint: "mba", "graduate", "first-year", "cs", etc.
        config:     Override CONFIG values
        save_files: Save raw .txt + structured .json to output/
        crawl:      If True, auto-discover pages. If False, scrape only the given URL.

    Returns:
        (raw_text, structured_data) tuple
    """
    cfg = {**CONFIG, **(config or {})}

    if not is_valid_url(url):
        raise ValueError(f"Invalid URL: {url}")

    t0 = datetime.now(timezone.utc)
    logger.info(f"▶ uni_scraper v2 | URL: {url} | program: '{program}' | crawl: {crawl}")

    all_raw_text = []
    all_extractions = []
    pages_meta = []

    try:
        if crawl:
            # ── CRAWL MODE: auto-discover pages ──────────────────────
            logger.info("=" * 50)
            logger.info("MODE: Focused Crawl (auto-discover)")
            logger.info("=" * 50)

            async with FocusedCrawler(cfg) as crawler:
                relevant_pages = await crawler.crawl(url, program=program)

            if not relevant_pages:
                logger.warning("No relevant pages found. Falling back to single-page scrape.")
                return await _scrape_single(url, cfg, t0, save_files)

            logger.info(f"\nExtracting data from {len(relevant_pages)} relevant pages …")

            for i, page in enumerate(relevant_pages):
                page_url = page.get("url", "")
                page_title = page.get("title", "")
                cleaned = page.get("cleaned_text", "")
                sections = page.get("sections", [])
                tables = page.get("tables", [])
                relevance = page.get("relevance_score", 0)

                logger.info(f"  [{i+1}/{len(relevant_pages)}] Extracting: {page_title[:50]} (score: {relevance})")

                # Collect raw text
                all_raw_text.append(f"\n{'=' * 60}")
                all_raw_text.append(f"PAGE: {page_url}")
                all_raw_text.append(f"TITLE: {page_title}")
                all_raw_text.append(f"RELEVANCE: {relevance}")
                all_raw_text.append(f"{'=' * 60}\n")
                all_raw_text.append(cleaned)

                # Extract structured data
                extracted = extract_structured_data(
                    raw_text=cleaned,
                    sections=sections,
                    tables=tables,
                    page_title=page_title,
                    url=page_url,
                )
                all_extractions.append(extracted)

                pages_meta.append({
                    "url": page_url,
                    "title": page_title,
                    "relevance_score": relevance,
                })

            # ── Merge all extractions ─────────────────────────────────
            logger.info("Merging extractions from all pages …")
            structured = merge_extractions(all_extractions, pages_meta)

        else:
            # ── SINGLE PAGE MODE ─────────────────────────────────────
            logger.info("=" * 50)
            logger.info("MODE: Single Page (no crawl)")
            logger.info("=" * 50)
            raw_text, structured = await _scrape_single(url, cfg, t0, save_files=False)
            all_raw_text.append(raw_text)
            pages_meta.append({"url": url, "title": structured.get("program", ""), "relevance_score": 0})

    except Exception as e:
        logger.error(f"Scrape failed: {e}")
        import traceback
        traceback.print_exc()
        return "", {"error": str(e)}

    # ── Finalize ──────────────────────────────────────────────────────
    combined_raw = "\n".join(all_raw_text)
    duration = (datetime.now(timezone.utc) - t0).total_seconds()

    structured["_metadata"] = {
        "scraped_at": t0.isoformat(),
        "duration_seconds": round(duration, 2),
        "start_url": url,
        "program_hint": program,
        "mode": "crawl" if crawl else "single",
        "pages_crawled": len(pages_meta),
        "total_text_length": len(combined_raw),
    }

    logger.info(f"\n✔ Complete in {duration:.1f}s")
    logger.info(f"  Pages crawled  : {len(pages_meta)}")
    logger.info(f"  Test scores    : {len(structured.get('test_scores', {}))}")
    logger.info(f"  Deadlines      : {len(structured.get('deadlines', []))}")
    logger.info(f"  Documents      : {len(structured.get('documents_required', []))}")
    logger.info(f"  Key sections   : {len(structured.get('key_sections', []))}")

    # ── Save files ────────────────────────────────────────────────────
    if save_files:
        out_dir = cfg.get("output_path", "output/")
        os.makedirs(out_dir, exist_ok=True)

        domain = get_domain(url).replace(".", "_").replace("www_", "")
        ts = t0.strftime("%Y%m%d_%H%M%S")
        tag = f"_{program}" if program else ""

        raw_path = os.path.join(out_dir, f"raw_{domain}{tag}_{ts}.txt")
        with open(raw_path, "w", encoding="utf-8") as f:
            f.write(f"uni_scraper v2.0 — Raw Text Dump\n")
            f.write(f"Start URL: {url}\n")
            f.write(f"Program: {program}\n")
            f.write(f"Pages: {len(pages_meta)}\n")
            f.write(f"Scraped: {t0.isoformat()}\n")
            f.write("=" * 60 + "\n")
            f.write(combined_raw)
        logger.info(f"  Raw  → {raw_path}")

        json_path = os.path.join(out_dir, f"structured_{domain}{tag}_{ts}.json")
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(structured, f, indent=2, ensure_ascii=False)
        logger.info(f"  JSON → {json_path}")

    return combined_raw, structured


async def _scrape_single(
    url: str,
    cfg: dict,
    t0: datetime,
    save_files: bool = False,
) -> Tuple[str, dict]:
    """Scrape a single URL (no crawling)."""
    async with BrowserManager(cfg) as browser:
        page_data = await browser.fetch_page(url)

    html = page_data.get("html", "")
    page_title = page_data.get("title", "")

    if not html:
        return "", {"error": "Empty HTML"}

    parser = HTMLParser(html)
    raw = parser.get_visible_text()
    cleaned = clean_text(remove_boilerplate(raw))
    sections = parser.get_structured_sections()
    tables = parser.get_tables()

    structured = extract_structured_data(
        raw_text=cleaned,
        sections=sections,
        tables=tables,
        page_title=page_title,
        url=url,
    )

    return cleaned, structured


def scrape_university_sync(
    url: str,
    program: str = "",
    config: Optional[dict] = None,
    save_files: bool = True,
    crawl: bool = True,
) -> Tuple[str, dict]:
    """Synchronous wrapper."""
    return asyncio.run(scrape_university(url, program, config, save_files, crawl))


__all__ = ["scrape_university", "scrape_university_sync", "CONFIG", "__version__"]
