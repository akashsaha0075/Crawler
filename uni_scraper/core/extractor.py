"""
extractor.py — Extracts structured admission data from raw scraped text.

Takes messy raw text → returns clean dict with only:
  program name, test scores, GPA, deadlines, fees, documents, etc.

Uses keyword proximity + regex patterns. No LLM needed.
"""

import re
import logging
from typing import Optional

logger = logging.getLogger(__name__)


# ── Score patterns ────────────────────────────────────────────────────
# Each pattern: (regex, group_index_for_score)
# These match things like "IELTS score of 7.0", "minimum TOEFL 100", etc.

SCORE_PATTERNS = {
    "ielts": [
        r"(?i)ielts[^.;]*?(?:score|band|minimum|of|:)\s*(?:of\s+)?(\d+\.?\d*)",
        r"(?i)ielts\s*[:=]\s*(\d+\.?\d*)",
        r"(?i)(?:minimum|min\.?)\s+ielts\s*(?:score)?\s*(?:of\s+)?(\d+\.?\d*)",
        r"(?i)ielts\s+(?:score\s+)?(\d+\.?\d*)\s+or\s+(?:above|higher|better)",
    ],
    "toefl": [
        r"(?i)toefl[^.;]*?(?:score|minimum|of|:)\s*(?:of\s+)?(\d{2,3})",
        r"(?i)toefl\s*(?:ibt)?\s*[:=]\s*(\d{2,3})",
        r"(?i)(?:minimum|min\.?)\s+toefl\s*(?:ibt)?\s*(?:score)?\s*(?:of\s+)?(\d{2,3})",
        r"(?i)toefl\s+(?:ibt\s+)?(?:score\s+)?(\d{2,3})\s+(?:or\s+)?(?:above|higher|better)",
    ],
    "gre": [
        r"(?i)gre[^.;]*?(?:score|minimum|of|:)\s*(?:of\s+)?(\d{3})",
        r"(?i)(?:minimum|min\.?)\s+gre\s*(?:score)?\s*(?:of\s+)?(\d{3})",
    ],
    "gmat": [
        r"(?i)gmat[^.;]*?(?:score|minimum|of|:)\s*(?:of\s+)?(\d{3})",
        r"(?i)(?:minimum|min\.?)\s+gmat\s*(?:score)?\s*(?:of\s+)?(\d{3})",
    ],
    "sat": [
        r"(?i)sat[^.;]*?(?:score|minimum|of|:)\s*(?:of\s+)?(\d{3,4})",
        r"(?i)(?:minimum|min\.?)\s+sat\s*(?:score)?\s*(?:of\s+)?(\d{3,4})",
    ],
    "act": [
        r"(?i)act[^.;]*?(?:score|minimum|of|:)\s*(?:of\s+)?(\d{2})",
        r"(?i)(?:minimum|min\.?)\s+act\s*(?:score)?\s*(?:of\s+)?(\d{2})",
        r"(?i)act\s*[:=]\s*(\d{2})",
    ],
    "duolingo": [
        r"(?i)duolingo[^.;]*?(?:score|minimum|of|:)\s*(?:of\s+)?(\d{2,3})",
        r"(?i)(?:minimum|min\.?)\s+(?:duolingo|det)\s*(?:score)?\s*(?:of\s+)?(\d{2,3})",
    ],
    "pte": [
        r"(?i)pte[^.;]*?(?:score|minimum|of|:)\s*(?:of\s+)?(\d{2})",
        r"(?i)(?:minimum|min\.?)\s+pte\s*(?:score)?\s*(?:of\s+)?(\d{2})",
        r"(?i)pearson[^.;]*?(?:score|minimum|of|:)\s*(?:of\s+)?(\d{2})",
    ],
}

GPA_PATTERNS = [
    r"(?i)(?:minimum|min\.?)\s+(?:cumulative\s+)?gpa\s*(?:of\s+)?(\d+\.?\d*)",
    r"(?i)gpa\s*(?:of\s+)?(\d+\.\d+)\s*(?:on|out\s+of|/)\s*(?:a\s+)?4\.0",
    r"(?i)(\d+\.\d+)\s+(?:cumulative\s+)?gpa",
    r"(?i)gpa\s*[:=]\s*(\d+\.?\d*)",
    r"(?i)gpa\s+(?:requirement|minimum)\s*[:=]?\s*(\d+\.?\d*)",
]


def extract_structured_data(
    raw_text: str,
    sections: list,
    tables: list,
    page_title: str = "",
    url: str = "",
) -> dict:
    """
    Extract structured admission information from scraped data.

    Args:
        raw_text:    Cleaned text from the page
        sections:    Structured sections [{heading, level, content}]
        tables:      Extracted tables [{headers, rows}]
        page_title:  Page title
        url:         Source URL

    Returns:
        Clean structured dict
    """
    result = {
        "university": _extract_university(page_title, url),
        "program": _extract_program(page_title, sections),
        "url": url,
        "test_scores": _extract_all_scores(raw_text),
        "gpa": _extract_gpa(raw_text),
        "deadlines": _extract_deadlines(raw_text, sections),
        "application_fee": _extract_fees(raw_text),
        "documents_required": _extract_documents(raw_text, sections),
        "work_experience": _extract_work_experience(raw_text),
        "english_proficiency": _extract_english_proficiency_block(raw_text),
        "additional_requirements": _extract_additional(sections),
        "key_sections": _extract_key_sections(sections),
        "tables": _clean_tables(tables),
    }

    # Remove empty/None values for cleanliness
    result = {k: v for k, v in result.items() if v}

    return result


# ── University & Program ──────────────────────────────────────────────

def _extract_university(title: str, url: str) -> str:
    """Extract university name from title or URL."""
    # Try from title: usually "Something | University Name" or "University Name - Something"
    separators = [" | ", " - ", " – ", " — ", " · "]
    for sep in separators:
        if sep in title:
            parts = title.split(sep)
            # Walk from last to first — university name is usually last
            for candidate in reversed(parts):
                candidate = candidate.strip()
                if len(candidate) >= 2:
                    return candidate

    # Fallback: extract from domain
    from uni_scraper.utils.url_helper import get_domain
    domain = get_domain(url)
    # Remove www. and .edu etc.
    name = domain.replace("www.", "").split(".")[0]
    return name.title()


def _extract_program(title: str, sections: list) -> str:
    """Extract program name from title or first meaningful heading."""
    # Try from title (usually the first part before separator)
    separators = [" | ", " - ", " – ", " — ", " · "]
    for sep in separators:
        if sep in title:
            return title.split(sep)[0].strip()

    # Fallback: first H1 or H2 heading
    for sec in sections:
        if sec.get("level", 99) <= 2:
            heading = sec["heading"]
            if len(heading) > 5:
                return heading

    return title.strip() if title else "Unknown Program"


# ── Score Extraction ──────────────────────────────────────────────────

def _extract_score(text: str, patterns: list) -> Optional[str]:
    """Try multiple regex patterns, return first match."""
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            return match.group(1)
    return None


def _extract_all_scores(text: str) -> dict:
    """Extract all test score requirements."""
    scores = {}
    for test_name, patterns in SCORE_PATTERNS.items():
        score = _extract_score(text, patterns)
        if score:
            # Also grab context around the score for details
            context = _get_context(text, test_name, window=200)
            scores[test_name] = {
                "minimum_score": score,
                "details": context,
            }
    return scores


def _extract_gpa(text: str) -> Optional[dict]:
    """Extract GPA requirements."""
    for pattern in GPA_PATTERNS:
        match = re.search(pattern, text)
        if match:
            score = match.group(1)
            context = _get_context(text, "gpa", window=200)
            return {
                "minimum": score,
                "scale": "4.0",
                "details": context,
            }

    # Check for "no minimum GPA" type statements
    no_min = re.search(r"(?i)(?:no|not?)\s+(?:set\s+)?minimum\s+gpa", text)
    if no_min:
        return {"minimum": "None stated", "details": _get_context(text, "gpa", window=200)}

    return None


# ── Deadlines ─────────────────────────────────────────────────────────

def _extract_deadlines(text: str, sections: list) -> list:
    """Extract application deadlines."""
    deadlines = []

    # Pattern: "Month Day, Year" or "Month Day" near deadline keywords
    date_pattern = r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\s+\d{1,2}(?:,?\s+\d{4})?"

    # Search near deadline keywords
    deadline_keywords = [
        "deadline", "due date", "due by", "priority date",
        "application.*due", "submit by", "must be received",
        "round 1", "round 2", "round 3",
        "early action", "early decision", "regular decision",
        "priority admission", "regular admission",
    ]

    for kw in deadline_keywords:
        kw_regex = re.compile(rf"(?i)({kw})[^.]*?({date_pattern})", re.IGNORECASE)
        for match in kw_regex.finditer(text):
            deadlines.append({
                "type": match.group(1).strip(),
                "date": match.group(2).strip(),
            })

    # Also check sections with "deadline" in heading
    for sec in sections:
        heading = sec.get("heading", "").lower()
        if any(kw in heading for kw in ["deadline", "date", "priority", "round"]):
            content = sec.get("content", "")
            dates = re.findall(date_pattern, content)
            for d in dates:
                deadlines.append({
                    "type": sec["heading"],
                    "date": d.strip(),
                })

    # Deduplicate
    seen = set()
    unique = []
    for dl in deadlines:
        key = f"{dl['type'].lower()}|{dl['date']}"
        if key not in seen:
            seen.add(key)
            unique.append(dl)

    return unique


# ── Fees ──────────────────────────────────────────────────────────────

def _extract_fees(text: str) -> Optional[dict]:
    """Extract application fee information."""
    fee_patterns = [
        r"(?i)(?:application|app\.?)\s+fee\s*(?:of|:)?\s*\$(\d+[\d,]*)",
        r"(?i)\$(\d+[\d,]*)\s*(?:nonrefundable|application)\s+fee",
        r"(?i)fee\s*[:=]\s*\$(\d+[\d,]*)",
    ]

    fees = {}
    for pattern in fee_patterns:
        matches = re.findall(pattern, text)
        if matches:
            fees["amount"] = f"${matches[0]}"
            break

    # Try to find specific resident/non-resident fees
    resident_fee = re.search(
        r"(?i)(?:arizona|state|in-state|domestic)\s+residents?\s*[:=]?\s*\$(\d+)", text
    )
    nonresident_fee = re.search(
        r"(?i)(?:non-?residents?|out-?of-?state|international)\s*[:=]?\s*\$(\d+)", text
    )

    if resident_fee:
        fees["resident"] = f"${resident_fee.group(1)}"
    if nonresident_fee:
        fees["non_resident"] = f"${nonresident_fee.group(1)}"

    if fees:
        fees["details"] = _get_context(text, "application fee", window=300)

    return fees if fees else None


# ── Documents ─────────────────────────────────────────────────────────

def _extract_documents(text: str, sections: list) -> list:
    """Extract required documents list."""
    doc_keywords = [
        "transcript", "letter of recommendation", "recommendation letter",
        "personal statement", "statement of purpose", "essay",
        "resume", "cv", "curriculum vitae",
        "portfolio", "writing sample",
        "financial document", "bank statement", "affidavit",
        "passport", "visa", "i-20",
        "test score", "score report",
        "diploma", "degree certificate",
    ]

    found = []
    text_lower = text.lower()

    for doc in doc_keywords:
        if doc in text_lower:
            context = _get_context(text, doc, window=150)
            found.append({
                "document": doc.title(),
                "details": context,
            })

    return found


# ── Work Experience ───────────────────────────────────────────────────

def _extract_work_experience(text: str) -> Optional[dict]:
    """Extract work experience requirements."""
    patterns = [
        r"(?i)(\d+)\s+years?\s+(?:of\s+)?(?:work|professional|full-time)\s+experience",
        r"(?i)(?:minimum|at\s+least)\s+(\d+)\s+years?\s+(?:of\s+)?(?:work|professional)",
        r"(?i)work\s+experience\s*(?:of\s+)?(?:at\s+least\s+)?(\d+)\s+years?",
    ]

    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            return {
                "minimum_years": match.group(1),
                "details": _get_context(text, "work experience", window=200),
            }

    # Check for "no work experience required"
    if re.search(r"(?i)(?:no|not)\s+require[ds]?\s+(?:any\s+)?(?:work|professional)\s+experience", text):
        return {"minimum_years": "0", "details": "No work experience required"}

    return None


# ── English Proficiency Block ─────────────────────────────────────────

def _extract_english_proficiency_block(text: str) -> Optional[str]:
    """Extract the full English proficiency paragraph as-is."""
    patterns = [
        r"(?i)((?:english\s+(?:language\s+)?proficiency|"
        r"if\s+(?:your|the)\s+(?:primary|native|first)\s+language\s+is\s+not\s+english|"
        r"international\s+(?:applicants?|students?)\s+(?:whose|are\s+required))"
        r"[^.]*(?:\.[^.]*?(?:TOEFL|IELTS|PTE|Duolingo)[^.]*){0,3}\.)",
    ]

    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            block = match.group(0).strip()
            if len(block) > 30:
                return block[:800]  # Cap at 800 chars

    return None


# ── Key Sections ──────────────────────────────────────────────────────

# Only keep sections whose headings match these keywords
KEEP_SECTION_KEYWORDS = [
    "admission", "requirement", "eligibility", "qualification",
    "deadline", "date", "fee", "cost", "tuition",
    "transcript", "document", "score", "test",
    "gpa", "ielts", "toefl", "gre", "gmat",
    "application", "apply", "how to",
    "international", "proficiency", "english",
    "scholarship", "financial", "fafsa",
    "first-year", "freshman", "graduate", "mba",
    "transfer", "experience", "prerequisite",
]


def _extract_key_sections(sections: list) -> list:
    """Keep only sections with admission-relevant headings."""
    kept = []
    for sec in sections:
        heading = sec.get("heading", "").lower()
        if any(kw in heading for kw in KEEP_SECTION_KEYWORDS):
            content = sec.get("content", "")
            if isinstance(content, str) and len(content) > 10:
                kept.append({
                    "heading": sec["heading"],
                    "content": content[:1000],  # Cap per section
                })
    return kept


# ── Additional Requirements ───────────────────────────────────────────

def _extract_additional(sections: list) -> list:
    """Extract any extra requirements from section headings."""
    additional_keywords = [
        "interview", "audition", "portfolio", "supplement",
        "prerequisite", "background check", "immunization",
        "housing", "orientation", "enrollment deposit",
    ]

    found = []
    for sec in sections:
        heading = sec.get("heading", "").lower()
        for kw in additional_keywords:
            if kw in heading:
                found.append({
                    "type": sec["heading"],
                    "details": sec.get("content", "")[:300],
                })
                break
    return found


# ── Tables ────────────────────────────────────────────────────────────

def _clean_tables(tables: list) -> list:
    """Keep only tables that have relevant data, skip empty/decorative ones."""
    useful = []
    for tbl in tables:
        rows = tbl.get("rows", [])
        if len(rows) < 1:
            continue
        # Check if table contains any admission-related keywords
        flat = " ".join(
            " ".join(str(c) for c in row) for row in rows
        ).lower()
        if any(kw in flat for kw in [
            "score", "gpa", "ielts", "toefl", "gre", "gmat",
            "deadline", "fee", "requirement", "minimum",
            "test", "program", "credit", "course",
        ]):
            useful.append(tbl)
    return useful


# ── Utility ───────────────────────────────────────────────────────────

def _get_context(text: str, keyword: str, window: int = 200) -> str:
    """Get text surrounding a keyword for context (word-boundary aware)."""
    # Use word boundary for short keywords to avoid partial matches
    # e.g. "act" matching "activity", "sat" matching "satisfy"
    pattern = rf"(?i)\b{re.escape(keyword)}\b"
    match = re.search(pattern, text)
    if not match:
        return ""

    idx = match.start()
    start = max(0, idx - 50)
    end = min(len(text), idx + window)
    snippet = text[start:end].strip()

    # Trim to sentence boundaries
    first_period = snippet.find(". ")
    if first_period > 0 and first_period < 30:
        snippet = snippet[first_period + 2:]
    last_period = snippet.rfind(".")
    if last_period > len(snippet) * 0.6:
        snippet = snippet[:last_period + 1]

    return snippet.strip()
