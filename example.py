"""
example.py — uni_scraper v2 demo

Shows 3 usage modes:
  1. Auto-crawl from homepage (discovers pages automatically)
  2. Auto-crawl with program hint
  3. Single-page mode (no crawl, exact URL)

Run:
    pip install -r requirements.txt
    playwright install chromium
    python example.py
"""

import asyncio
import json
from uni_scraper import scrape_university


async def demo_crawl():
    """Demo 1: Give homepage → system finds admission pages automatically."""
    print("\n" + "=" * 60)
    print("  DEMO 1: Auto-crawl from homepage")
    print("=" * 60)

    url = "https://admission.asu.edu"
    program = "first-year"

    print(f"  URL     : {url}")
    print(f"  Program : {program}")
    print(f"  Mode    : crawl (auto-discover pages)\n")

    raw, data = await scrape_university(url, program=program)

    _print_summary(data)


async def demo_single_page():
    """Demo 2: Direct URL, no crawling."""
    print("\n" + "=" * 60)
    print("  DEMO 2: Single page (no crawl)")
    print("=" * 60)

    url = "https://meche.mit.edu/education/prospective-students/graduate/apply"

    print(f"  URL  : {url}")
    print(f"  Mode : single (no crawl)\n")

    raw, data = await scrape_university(url, crawl=False)

    _print_summary(data)


def _print_summary(data: dict):
    """Pretty-print the structured output summary."""
    print("\n  ─── RESULT ───")
    print(f"  University : {data.get('university', 'N/A')}")
    print(f"  Program    : {data.get('program', 'N/A')}")

    scores = data.get("test_scores", {})
    if scores:
        print(f"  Test Scores:")
        for test, info in scores.items():
            src = info.get("source", "")
            src_short = src.split("/")[-1][:30] if src else ""
            print(f"    {test.upper():10s} → min {info['minimum_score']:>5s}  ({src_short})")

    gpa = data.get("gpa")
    if gpa:
        print(f"  GPA        : {gpa.get('minimum', 'N/A')} / {gpa.get('scale', '4.0')}")

    deadlines = data.get("deadlines", [])
    if deadlines:
        print(f"  Deadlines  : {len(deadlines)}")
        for dl in deadlines[:3]:
            print(f"    {dl['type'][:35]:35s} → {dl['date']}")

    fee = data.get("application_fee")
    if fee:
        parts = []
        if fee.get("amount"):
            parts.append(fee["amount"])
        if fee.get("resident"):
            parts.append(f"resident={fee['resident']}")
        if fee.get("non_resident"):
            parts.append(f"intl={fee['non_resident']}")
        print(f"  App Fee    : {', '.join(parts)}")

    docs = data.get("documents_required", [])
    if docs:
        doc_names = [d["document"] for d in docs[:8]]
        print(f"  Documents  : {', '.join(doc_names)}")

    sources = data.get("sources", [])
    if sources:
        print(f"  Sources    : {len(sources)} pages")
        for s in sources[:5]:
            print(f"    [{s.get('relevance_score', 0):2d}] {s['url'][:70]}")

    meta = data.get("_metadata", {})
    if meta:
        print(f"  Duration   : {meta.get('duration_seconds', 0)}s")
        print(f"  Pages      : {meta.get('pages_crawled', 0)}")

    print(f"\n  ✔ Files saved to output/\n")


async def main():
    print("╔══════════════════════════════════════════════════════════╗")
    print("║          uni_scraper v2.0 — Demo                       ║")
    print("╚══════════════════════════════════════════════════════════╝")

    await demo_crawl()
    # Uncomment to also run single-page demo:
    # await demo_single_page()


if __name__ == "__main__":
    asyncio.run(main())
