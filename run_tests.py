"""
run_tests.py — Automated test runner for uni_scraper Phase 1.

Usage:
    python run_tests.py                  # Run ALL tests (1 URL per category)
    python run_tests.py --category static_html   # Run one category
    python run_tests.py --url "https://..."      # Test a single URL
    python run_tests.py --quick                   # Fast: 1 URL per category, no delay
"""

import asyncio
import argparse
import json
import sys
import os

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from uni_scraper import scrape_university
from uni_scraper.core.parser import HTMLParser
from test_urls import ALL_TEST_URLS


def color(text, code):
    return f"\033[{code}m{text}\033[0m"

GREEN  = lambda t: color(t, "32")
RED    = lambda t: color(t, "31")
YELLOW = lambda t: color(t, "33")
CYAN   = lambda t: color(t, "36")
BOLD   = lambda t: color(t, "1")


async def test_single_url(url: str, name: str = "", keywords: list = None):
    """Scrape one URL and print a pass/fail report."""
    print(f"\n{'─' * 60}")
    print(BOLD(f"  Testing: {name or url}"))
    print(f"  URL: {url}")
    print(f"{'─' * 60}")

    try:
        result = await scrape_university(
            url,
            save_json=True,
            config={"scroll_steps": 3, "scroll_pause": 0.5},
        )
    except Exception as e:
        print(RED(f"  ✗ CRASHED: {e}"))
        return False

    errors = result.get("errors", [])
    meta = result.get("metadata", {})
    passed = True

    # ── Check: Got HTML ───────────────────────────────────────────
    status = meta.get("status_code")
    if status and status == 200:
        print(GREEN(f"  ✓ HTTP {status}"))
    elif status:
        print(YELLOW(f"  ⚠ HTTP {status}"))
    else:
        print(RED(f"  ✗ No HTTP response"))
        passed = False

    # ── Check: Text extracted ─────────────────────────────────────
    text_len = meta.get("text_length", 0)
    if text_len > 100:
        print(GREEN(f"  ✓ Text extracted: {text_len:,} chars"))
    elif text_len > 0:
        print(YELLOW(f"  ⚠ Low text: {text_len} chars (JS may not have rendered)"))
    else:
        print(RED(f"  ✗ No text extracted"))
        passed = False

    # ── Check: Sections ───────────────────────────────────────────
    n_sections = len(result.get("structured_sections", []))
    if n_sections > 0:
        print(GREEN(f"  ✓ Sections: {n_sections}"))
    else:
        print(YELLOW(f"  ⚠ No structured sections found"))

    # ── Check: Tables ─────────────────────────────────────────────
    n_tables = meta.get("tables_found", 0)
    if n_tables > 0:
        print(GREEN(f"  ✓ Tables: {n_tables}"))
    else:
        print(f"  ○ No tables (may be expected)")

    # ── Check: Links ──────────────────────────────────────────────
    n_links = meta.get("links_found", 0)
    n_pdfs = meta.get("pdf_links_found", 0)
    print(f"  ○ Links: {n_links} total, {n_pdfs} PDFs")

    # ── Check: Keyword matching (if keywords provided) ────────────
    if keywords and result.get("raw_text"):
        from uni_scraper.core.parser import HTMLParser
        # Re-parse just for keyword test since we have raw HTML saved
        text = result["cleaned_text"].lower()
        found = [kw for kw in keywords if kw.lower() in text]
        missing = [kw for kw in keywords if kw.lower() not in text]

        if found:
            print(GREEN(f"  ✓ Keywords found: {', '.join(found)}"))
        if missing:
            print(YELLOW(f"  ⚠ Keywords missing: {', '.join(missing)}"))

    # ── Check: Errors ─────────────────────────────────────────────
    if errors:
        for err in errors:
            print(RED(f"  ✗ Error: {err}"))
        passed = False

    # ── Timing ────────────────────────────────────────────────────
    duration = meta.get("scrape_duration_seconds", 0)
    print(f"  ⏱  {duration}s")

    status_icon = GREEN("PASS") if passed else RED("FAIL")
    print(f"\n  Result: {status_icon}")

    return passed


async def run_category(category: str, quick: bool = False):
    """Run tests for one category."""
    urls = ALL_TEST_URLS.get(category, [])
    if not urls:
        print(RED(f"Unknown category: {category}"))
        return 0, 0

    items = urls[:1] if quick else urls
    passed = 0
    total = len(items)

    for item in items:
        keywords = item.get("keywords")
        ok = await test_single_url(item["url"], item["name"], keywords)
        if ok:
            passed += 1
        await asyncio.sleep(2)  # Polite delay between sites

    return passed, total


async def main():
    parser = argparse.ArgumentParser(description="uni_scraper Phase 1 test runner")
    parser.add_argument("--category", type=str, help="Test one category only")
    parser.add_argument("--url", type=str, help="Test a single URL")
    parser.add_argument("--quick", action="store_true",
                       help="Quick mode: 1 URL per category")
    args = parser.parse_args()

    print(BOLD("\n╔══════════════════════════════════════════════════════════╗"))
    print(BOLD("║          uni_scraper Phase 1 — Test Runner              ║"))
    print(BOLD("╚══════════════════════════════════════════════════════════╝"))

    total_passed = 0
    total_tests = 0

    if args.url:
        ok = await test_single_url(args.url)
        total_tests = 1
        total_passed = 1 if ok else 0

    elif args.category:
        p, t = await run_category(args.category, args.quick)
        total_passed += p
        total_tests += t

    else:
        for cat in ALL_TEST_URLS:
            print(f"\n{'═' * 60}")
            print(CYAN(BOLD(f"  CATEGORY: {cat.upper().replace('_', ' ')}")))
            print(f"{'═' * 60}")
            p, t = await run_category(cat, quick=args.quick or True)
            total_passed += p
            total_tests += t

    # ── Summary ───────────────────────────────────────────────────
    print(f"\n{'═' * 60}")
    print(BOLD("  SUMMARY"))
    print(f"{'═' * 60}")
    print(f"  Total:  {total_tests}")
    print(f"  Passed: {GREEN(str(total_passed))}")
    print(f"  Failed: {RED(str(total_tests - total_passed))}")
    print(f"{'═' * 60}\n")

    return 0 if total_passed == total_tests else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
