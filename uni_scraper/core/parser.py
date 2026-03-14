"""
parser.py - BeautifulSoup HTML parsing and structured extraction.
"""

import re
import logging
from bs4 import BeautifulSoup, Comment

logger = logging.getLogger(__name__)


class HTMLParser:
    """Parses rendered HTML and extracts text, tables, links, images."""

    SKIP_TAGS = {
        "script", "style", "noscript", "meta", "link",
        "header", "footer", "nav", "aside", "form", "button",
        "svg", "canvas", "video", "audio", "iframe",
    }

    def __init__(self, html: str):
        self.soup = BeautifulSoup(html, "lxml")
        self._clean()

    # Class/ID substrings that indicate non-content UI chrome
    JUNK_PATTERNS = [
        "cookie", "consent", "gdpr", "privacy-banner", "privacy-policy",
        "onetrust", "cc-banner", "cc-window", "cc-compliance",
        "popup", "modal", "overlay", "chat-widget", "chatbot",
        "newsletter-signup", "subscribe-form", "social-share",
        "skip-link", "back-to-top", "announcement-bar",
    ]

    def _clean(self):
        """Remove non-content elements: tags, comments, cookie banners, etc."""
        # 1. Comments
        for c in self.soup.find_all(string=lambda t: isinstance(t, Comment)):
            c.extract()

        # 2. Known non-content tags
        for tag in self.SKIP_TAGS:
            for el in self.soup.find_all(tag):
                el.decompose()

        # 3. Cookie banners, consent dialogs, privacy overlays
        #    Match by id, class, aria-label, or role attributes
        for el in self.soup.find_all(True):
            try:
                if not hasattr(el, "attrs") or el.attrs is None:
                    continue
                el_id = el.attrs.get("id", "") or ""
                el_class = el.attrs.get("class", []) or []
                el_aria = el.attrs.get("aria-label", "") or ""
                el_role = el.attrs.get("role", "") or ""

                class_str = " ".join(el_class) if isinstance(el_class, list) else str(el_class)
                attrs_text = f"{el_id} {class_str} {el_aria} {el_role}".lower()

                if any(p in attrs_text for p in self.JUNK_PATTERNS):
                    el.decompose()
            except (AttributeError, TypeError):
                continue

    # ── text extraction ────────────────────────────────────────────────

    def get_visible_text(self) -> str:
        """All visible text, newline-separated."""
        body = self.soup.find("body") or self.soup
        text = body.get_text(separator="\n", strip=True)
        text = re.sub(r"\n{3,}", "\n\n", text)
        text = re.sub(r"[ \t]+", " ", text)
        return text.strip()

    # Heading keywords that signal non-content sections (second safety net)
    JUNK_HEADINGS = [
        "cookie", "privacy", "consent", "gdpr", "gpc detect",
        "analytics cookie", "marketing cookie", "functional cookie",
        "personalization storage", "security storage",
        "ad personalization", "ad user data", "your privacy",
        "strictly necessary",
    ]

    def get_structured_sections(self) -> list:
        """
        Group content by headings.
        Returns: [{heading, level, content}, ...]
        """
        body = self.soup.find("body") or self.soup
        sections = []
        cur = {"heading": "Introduction", "level": 0, "content": []}

        for el in body.descendants:
            if el.name and re.match(r"^h[1-6]$", el.name):
                if cur["content"]:
                    cur["content"] = "\n".join(cur["content"])
                    sections.append(cur)
                cur = {
                    "heading": el.get_text(strip=True),
                    "level": int(el.name[1]),
                    "content": [],
                }
            elif el.name in ("p", "li", "td", "dd", "blockquote"):
                t = el.get_text(strip=True)
                if t and len(t) > 5:
                    cur["content"].append(t)

        if cur["content"]:
            cur["content"] = "\n".join(cur["content"])
            sections.append(cur)

        # Filter out junk sections by heading
        sections = [
            s for s in sections
            if not any(junk in s["heading"].lower() for junk in self.JUNK_HEADINGS)
        ]

        return sections

    # ── tables ─────────────────────────────────────────────────────────

    def get_tables(self) -> list:
        """
        Extract HTML tables as [{headers:[...], rows:[[...],...]}]
        """
        tables = []
        for tbl in self.soup.find_all("table"):
            data = {"headers": [], "rows": []}

            thead = tbl.find("thead")
            if thead:
                data["headers"] = [
                    c.get_text(strip=True) for c in thead.find_all(["th", "td"])
                ]
            else:
                first = tbl.find("tr")
                if first:
                    ths = first.find_all("th")
                    if ths:
                        data["headers"] = [th.get_text(strip=True) for th in ths]

            body = tbl.find("tbody") or tbl
            for row in body.find_all("tr"):
                cells = [c.get_text(strip=True) for c in row.find_all(["td", "th"])]
                if cells and any(cells):
                    data["rows"].append(cells)

            if data["rows"]:
                tables.append(data)
        return tables

    # ── links ──────────────────────────────────────────────────────────

    def get_links(self, base_url: str = "") -> list:
        """All links: [{text, href, is_pdf}]"""
        from uni_scraper.utils.url_helper import resolve_url

        links, seen = [], set()
        for a in self.soup.find_all("a", href=True):
            href = a["href"].strip()
            if not href or href.startswith(("#", "javascript:", "mailto:", "tel:")):
                continue
            if base_url:
                href = resolve_url(base_url, href)
            if href in seen:
                continue
            seen.add(href)
            links.append({
                "text": a.get_text(strip=True),
                "href": href,
                "is_pdf": href.lower().endswith(".pdf"),
            })
        return links

    def get_pdf_links(self, base_url: str = "") -> list:
        return [l for l in self.get_links(base_url) if l["is_pdf"]]

    # ── images ─────────────────────────────────────────────────────────

    def get_images(self, base_url: str = "") -> list:
        """All images: [{src, alt, width, height}]"""
        from uni_scraper.utils.url_helper import resolve_url

        imgs = []
        for img in self.soup.find_all("img"):
            src = img.get("src", "")
            if not src:
                continue
            if base_url:
                src = resolve_url(base_url, src)
            imgs.append({
                "src": src,
                "alt": img.get("alt", ""),
                "width": img.get("width"),
                "height": img.get("height"),
            })
        return imgs

    # ── keyword search ─────────────────────────────────────────────────

    def find_by_keywords(self, keywords: list) -> list:
        """
        Find text snippets containing any of the given keywords.
        Returns: [{keyword, text, tag}]
        """
        matches = []
        body = self.soup.find("body") or self.soup

        for el in body.find_all(text=True):
            text = el.strip()
            if not text or len(text) < 10:
                continue
            lower = text.lower()
            for kw in keywords:
                if kw.lower() in lower:
                    parent = el.parent
                    if parent:
                        matches.append({
                            "keyword": kw,
                            "text": parent.get_text(strip=True)[:500],
                            "tag": parent.name,
                        })
                    break
        return matches
