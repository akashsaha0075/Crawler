"""
crawler.py — Focused university crawler.

Given ANY university URL, automatically discovers admission/requirement
pages by scoring internal links and following the most relevant ones.

No LLM needed — pure keyword scoring + URL pattern matching.
"""

import re
import asyncio
import logging
from typing import Optional
from urllib.parse import urlparse

from uni_scraper.config import CONFIG
from uni_scraper.core.browser import BrowserManager
from uni_scraper.core.parser import HTMLParser
from uni_scraper.utils.url_helper import get_domain, resolve_url, is_valid_url
from uni_scraper.utils.cleaner import clean_text, remove_boilerplate
from uni_scraper.utils.rate_limiter import RateLimiter

logger = logging.getLogger(__name__)


def _get_root_domain(domain: str) -> str:
    """
    Extract root domain from a full domain.
    e.g. "admission.asu.edu" → "asu.edu"
         "www.mit.edu" → "mit.edu"
         "business.fiu.edu" → "fiu.edu"
    """
    parts = domain.lower().split(".")
    # Handle .edu, .com, .ac.uk, .edu.au etc.
    if len(parts) >= 3 and parts[-1] in ("uk", "au", "nz", "za"):
        return ".".join(parts[-3:])  # e.g. ox.ac.uk
    if len(parts) >= 2:
        return ".".join(parts[-2:])  # e.g. asu.edu, mit.edu
    return domain


# ══════════════════════════════════════════════════════════════════════
# SCORING RULES
# ══════════════════════════════════════════════════════════════════════

# Positive: URL/anchor text contains these → boost score
BOOST_KEYWORDS = {
    # Core admission terms
    "admission":       10,
    "admissions":      10,
    "requirement":     10,
    "requirements":    10,
    "eligibility":      8,
    "apply":            8,
    "application":      7,
    "how-to-apply":     9,
    "how_to_apply":     9,
    # International / English proficiency
    "international":    6,
    "ielts":            8,
    "toefl":            8,
    "english-proficiency": 9,
    "english-language":  8,
    "language-requirement": 9,
    # Test scores
    "gpa":              6,
    "gre":              6,
    "gmat":             6,
    "test-score":       7,
    "standardized":     5,
    # Financials
    "fee":              4,
    "tuition":          4,
    "cost":             3,
    "financial-aid":    3,
    "scholarship":      3,
    # Logistics
    "deadline":         5,
    "dates":            3,
    "checklist":        6,
    # Program types
    "graduate":         4,
    "undergraduate":    4,
    "masters":          4,
    "doctoral":         3,
    "phd":              3,
    "mba":              5,
    "first-year":       5,
    "freshman":         5,
    "transfer":         4,
    # Page types
    "prospective":      5,
    "future-student":   5,
    "new-student":      4,
}

# Negative: URL/anchor text contains these → penalize score
PENALTY_KEYWORDS = {
    "news":            -5,
    "blog":            -5,
    "article":         -4,
    "event":           -5,
    "calendar":        -5,
    "faculty":         -3,
    "staff":           -3,
    "directory":       -4,
    "library":         -5,
    "login":           -8,
    "portal":          -4,
    "signin":          -8,
    "sign-in":         -8,
    "career":          -5,
    "jobs":            -5,
    "employment":      -5,
    "research":        -3,
    "alumni":          -3,
    "giving":          -5,
    "donate":          -5,
    "athletics":       -5,
    "sports":          -5,
    "housing":         -2,
    "dining":          -4,
    "parking":         -5,
    "map":             -4,
    "contact":         -2,
    "about":           -2,
    "privacy":         -5,
    "cookie":          -8,
    "terms":           -5,
    "sitemap":         -5,
    "search":          -3,
    ".pdf":            -1,   # Slight penalty — we can't crawl PDFs yet
    ".jpg":           -10,
    ".png":           -10,
    ".mp4":           -10,
}

# Keywords that indicate a page's CONTENT is relevant
# Two tiers: STRONG (the page likely HAS requirement data)
#             GENERAL (the page is admission-related, worth following links from)
CONTENT_STRONG_KEYWORDS = [
    "ielts", "toefl", "gpa", "gmat", "gre", "sat score", "act score",
    "duolingo", "pte", "pearson",
    "minimum score", "minimum gpa", "required score",
    "application fee", "application deadline",
    "transcript", "recommendation letter", "letter of recommendation",
    "statement of purpose", "personal statement",
    "english proficiency", "language requirement",
    "admission requirement", "eligibility criteria",
    "work experience", "professional experience",
    "competency requirement", "aptitude requirement",
    "nonrefundable", "fee waiver",
]

CONTENT_GENERAL_KEYWORDS = [
    "admission", "requirement", "apply", "application",
    "deadline", "prerequisite", "eligibility",
    "undergraduate", "graduate", "transfer",
    "first-year", "freshman", "international student",
    "financial aid", "scholarship", "tuition",
    "how to apply", "checklist",
]


# ══════════════════════════════════════════════════════════════════════
# LINK SCORER
# ══════════════════════════════════════════════════════════════════════

def score_link(href: str, anchor_text: str, program_hint: str = "") -> int:
    """
    Score a link's relevance to admission requirements.
    Higher score = more likely to contain requirement data.
    """
    text = f"{href} {anchor_text}".lower()
    score = 0

    # Apply boost keywords
    for keyword, points in BOOST_KEYWORDS.items():
        if keyword in text:
            score += points

    # Apply penalty keywords
    for keyword, points in PENALTY_KEYWORDS.items():
        if keyword in text:
            score += points  # points are already negative

    # Program-specific boost
    if program_hint:
        hint = program_hint.lower()
        if hint in text:
            score += 8
        # Common program aliases
        aliases = {
            "mba": ["mba", "business", "management"],
            "cs": ["computer-science", "cs", "computing", "eecs"],
            "engineering": ["engineering", "engineer"],
            "medicine": ["medicine", "medical", "md"],
            "law": ["law", "legal", "jd", "juris"],
            "first-year": ["first-year", "freshman", "first_year", "freshmen"],
            "undergraduate": ["undergraduate", "undergrad", "bachelors"],
            "graduate": ["graduate", "grad", "masters", "doctoral", "phd"],
        }
        for key, terms in aliases.items():
            if hint in [key] + terms:
                for term in terms:
                    if term in text:
                        score += 5
                        break

    return score


def score_page_content(text: str) -> tuple:
    """
    Score how relevant a page's actual content is.
    Returns (strong_score, general_score).
    
    strong_score: page has actual requirement data (ielts, gpa, deadlines...)
    general_score: page is admission-related (apply, requirement, deadline...)
    """
    text_lower = text.lower()
    strong = 0
    for keyword in CONTENT_STRONG_KEYWORDS:
        strong += len(re.findall(rf"\b{re.escape(keyword)}\b", text_lower))
    general = 0
    for keyword in CONTENT_GENERAL_KEYWORDS:
        general += len(re.findall(rf"\b{re.escape(keyword)}\b", text_lower))
    return (strong, general)


# ══════════════════════════════════════════════════════════════════════
# FOCUSED CRAWLER
# ══════════════════════════════════════════════════════════════════════

class FocusedCrawler:
    """
    Crawls a university site to discover admission requirement pages.

    Usage:
        async with FocusedCrawler(config) as crawler:
            pages = await crawler.crawl("https://mit.edu", program="mba")
    """

    def __init__(self, config: Optional[dict] = None):
        self.config = config or CONFIG
        self.browser = BrowserManager(self.config)
        self.rate_limiter = RateLimiter(self.config)
        self.visited = set()
        self.results = []    # List of {url, title, text, sections, tables, score}
        self.max_pages = self.config.get("max_crawl_pages", 15)
        self.max_depth = self.config.get("max_crawl_depth", 2)
        self.min_link_score = self.config.get("min_link_score", 5)
        self.min_content_score = self.config.get("min_content_score", 3)

    async def __aenter__(self):
        await self.browser.start()
        return self

    async def __aexit__(self, *exc):
        await self.browser.close()

    async def crawl(self, start_url: str, program: str = "") -> list:
        """
        Crawl starting from start_url, discover relevant pages.

        Args:
            start_url: Any page on the university website
            program:   Hint like "mba", "graduate", "first-year", etc.

        Returns:
            List of relevant page dicts:
            [{url, title, cleaned_text, sections, tables, relevance_score}]
        """
        self.visited.clear()
        self.results.clear()

        base_domain = get_domain(start_url)
        # Extract root domain for flexible matching
        # e.g. "admission.asu.edu" → "asu.edu" so links to "www.asu.edu" also match
        root_domain = _get_root_domain(base_domain)
        logger.info(f"Crawl starting: {start_url} (domain: {base_domain}, root: {root_domain})")
        logger.info(f"Program hint: '{program}' | Max pages: {self.max_pages} | Max depth: {self.max_depth}")

        # ── Stage 1: Fetch seed page ─────────────────────────────────
        logger.info("Stage 1: Fetching seed page …")
        seed_data = await self._fetch_and_parse(start_url)
        if not seed_data:
            logger.error("Failed to fetch seed page.")
            return []

        # Score the seed page itself
        strong, general = score_page_content(seed_data["cleaned_text"])
        if strong >= self.min_content_score:
            seed_data["relevance_score"] = strong
            self.results.append(seed_data)
            logger.info(f"  Seed page has requirement data (strong: {strong}, general: {general})")
        else:
            logger.info(f"  Seed page is a landing page (strong: {strong}, general: {general}) — will follow links")

        # ── Stage 2: Discover and score links ─────────────────────────
        logger.info("Stage 2: Discovering links from seed page …")
        seed_links = seed_data.get("links", [])
        scored_links = []

        for link in seed_links:
            href = link.get("href", "")
            text = link.get("text", "")

            # Skip external links, already visited, non-HTTP
            if not is_valid_url(href):
                continue
            if _get_root_domain(get_domain(href)) != root_domain:
                continue
            if href in self.visited:
                continue

            link_score = score_link(href, text, program)
            if link_score >= self.min_link_score:
                scored_links.append({
                    "url": href,
                    "text": text,
                    "score": link_score,
                })

        # Sort by score, take top candidates
        scored_links.sort(key=lambda x: x["score"], reverse=True)
        top_links = scored_links[:self.max_pages]

        logger.info(f"  Found {len(seed_links)} total links, "
                    f"{len(scored_links)} scored above threshold, "
                    f"following top {len(top_links)}")

        for sl in top_links[:5]:
            logger.info(f"    Score {sl['score']:3d} | {sl['text'][:40]:40s} | {sl['url'][:60]}")

        # ── Stage 3: Crawl top links (depth 1) ────────────────────────
        logger.info("Stage 3: Crawling top-scored pages (depth 1) …")
        depth2_candidates = []

        for i, link in enumerate(top_links):
            if len(self.visited) >= self.max_pages * 2:  # Visit limit (separate from results limit)
                logger.info(f"  Visit limit reached. Stopping depth-1.")
                break

            if link["url"] in self.visited:
                continue

            await self.rate_limiter.wait()
            logger.info(f"  [{i+1}/{len(top_links)}] Fetching: {link['url'][:80]}")

            page_data = await self._fetch_and_parse(link["url"])
            if not page_data:
                continue

            strong, general = score_page_content(page_data["cleaned_text"])
            page_data["relevance_score"] = strong
            page_data["link_score"] = link["score"]

            if strong >= self.min_content_score:
                # Page has actual requirement data → save it
                self.results.append(page_data)
                logger.info(f"    ✓ Has requirement data (strong: {strong}, general: {general})")
            else:
                logger.info(f"    → Landing/hub page (strong: {strong}, general: {general}) — following its links")

            # ALWAYS collect depth-2 candidates from EVERY fetched page
            # This is the key fix: landing pages link to requirement pages
            if self.max_depth >= 2:
                for child_link in page_data.get("links", []):
                    child_href = child_link.get("href", "")
                    if (is_valid_url(child_href)
                            and _get_root_domain(get_domain(child_href)) == root_domain
                            and child_href not in self.visited):
                        child_score = score_link(
                            child_href, child_link.get("text", ""), program
                        )
                        if child_score >= self.min_link_score:
                            depth2_candidates.append({
                                "url": child_href,
                                "text": child_link.get("text", ""),
                                "score": child_score,
                                "parent": link["url"],
                            })

        # ── Stage 4: Crawl depth-2 candidates ─────────────────────────
        if depth2_candidates and len(self.results) < self.max_pages:
            # Deduplicate and sort
            seen = set()
            unique_d2 = []
            for c in depth2_candidates:
                if c["url"] not in seen and c["url"] not in self.visited:
                    seen.add(c["url"])
                    unique_d2.append(c)
            unique_d2.sort(key=lambda x: x["score"], reverse=True)
            remaining = self.max_pages - len(self.results)
            depth2_batch = unique_d2[:max(remaining, 10)]  # Fetch at least 10 depth-2 pages

            if depth2_batch:
                logger.info(f"Stage 4: Crawling depth-2 pages ({len(depth2_batch)} candidates) …")
                for sl in depth2_batch[:5]:
                    logger.info(f"    Score {sl['score']:3d} | {sl['text'][:40]:40s} | {sl['url'][:60]}")

                for i, link in enumerate(depth2_batch):
                    if len(self.results) >= self.max_pages:
                        break
                    if link["url"] in self.visited:
                        continue

                    await self.rate_limiter.wait()
                    logger.info(f"  [D2 {i+1}/{len(depth2_batch)}] {link['url'][:80]}")

                    page_data = await self._fetch_and_parse(link["url"])
                    if not page_data:
                        continue

                    strong, general = score_page_content(page_data["cleaned_text"])
                    if strong >= self.min_content_score:
                        page_data["relevance_score"] = strong
                        page_data["link_score"] = link["score"]
                        self.results.append(page_data)
                        logger.info(f"    ✓ Has requirement data (strong: {strong})")
                    else:
                        logger.info(f"    → No requirement data (strong: {strong}, general: {general})")

        # Sort results by relevance
        self.results.sort(key=lambda x: x.get("relevance_score", 0), reverse=True)

        logger.info(
            f"Crawl complete: {len(self.visited)} pages visited, "
            f"{len(self.results)} relevant pages found."
        )

        return self.results

    async def _fetch_and_parse(self, url: str) -> Optional[dict]:
        """Fetch a page and parse it. Returns structured dict or None."""
        if url in self.visited:
            return None
        self.visited.add(url)

        try:
            page_data = await self.browser.fetch_page(url)
            html = page_data.get("html", "")
            if not html:
                return None

            parser = HTMLParser(html)
            raw = parser.get_visible_text()
            cleaned = clean_text(remove_boilerplate(raw))

            if len(cleaned) < 50:
                return None

            return {
                "url": url,
                "final_url": page_data.get("final_url", url),
                "title": page_data.get("title", ""),
                "status_code": page_data.get("status_code"),
                "cleaned_text": cleaned,
                "sections": parser.get_structured_sections(),
                "tables": parser.get_tables(),
                "links": parser.get_links(base_url=url),
                "pdf_links": parser.get_pdf_links(base_url=url),
            }

        except Exception as e:
            logger.warning(f"Error fetching {url}: {e}")
            return None
