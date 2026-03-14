"""
merger.py — Merges structured extraction results from multiple pages
into a single clean JSON output.

Handles deduplication, conflict resolution, and source attribution.
"""

import logging
from typing import Optional

logger = logging.getLogger(__name__)


def merge_extractions(extractions: list, pages_meta: list) -> dict:
    """
    Merge multiple per-page extraction dicts into one unified result.

    Args:
        extractions: List of dicts from extractor.extract_structured_data()
        pages_meta:  List of {url, title, relevance_score} for source tracking

    Returns:
        Single merged dict with source attribution.
    """
    if not extractions:
        return {}

    if len(extractions) == 1:
        result = extractions[0]
        result["sources"] = pages_meta
        return result

    logger.info(f"Merging {len(extractions)} page extractions …")

    merged = {
        "university": _merge_university(extractions),
        "program": _merge_program(extractions),
        "test_scores": _merge_scores(extractions),
        "gpa": _merge_gpa(extractions),
        "deadlines": _merge_deadlines(extractions),
        "application_fee": _merge_fees(extractions),
        "documents_required": _merge_documents(extractions),
        "work_experience": _merge_work_experience(extractions),
        "english_proficiency": _merge_english_proficiency(extractions),
        "additional_requirements": _merge_additional(extractions),
        "key_sections": _merge_sections(extractions),
        "tables": _merge_tables(extractions),
        "sources": pages_meta,
    }

    # Remove empty values
    merged = {k: v for k, v in merged.items() if v}

    return merged


# ── University / Program ──────────────────────────────────────────────

def _merge_university(extractions: list) -> str:
    """Take the longest/most specific university name."""
    names = [e.get("university", "") for e in extractions if e.get("university")]
    if not names:
        return ""
    # Prefer longer names (more specific), e.g., "Arizona State University" > "ASU"
    return max(names, key=len)


def _merge_program(extractions: list) -> str:
    """Take the most specific program name."""
    programs = [e.get("program", "") for e in extractions if e.get("program")]
    if not programs:
        return ""
    # Prefer names with admission-related keywords
    scored = []
    for p in programs:
        s = 0
        pl = p.lower()
        for kw in ["requirement", "admission", "mba", "graduate", "program"]:
            if kw in pl:
                s += 1
        scored.append((s, len(p), p))
    scored.sort(reverse=True)
    return scored[0][2]


# ── Test Scores ───────────────────────────────────────────────────────

def _merge_scores(extractions: list) -> dict:
    """Union of all test scores. On conflict, keep all with source URLs."""
    merged_scores = {}

    for ext in extractions:
        scores = ext.get("test_scores", {})
        source_url = ext.get("url", "")

        for test_name, info in scores.items():
            if test_name not in merged_scores:
                # First time seeing this test
                merged_scores[test_name] = {
                    "minimum_score": info.get("minimum_score", ""),
                    "details": info.get("details", ""),
                    "source": source_url,
                }
            else:
                # Already have this test — keep if different score
                existing = merged_scores[test_name]["minimum_score"]
                new_score = info.get("minimum_score", "")
                if new_score and new_score != existing:
                    # Conflict — keep both
                    merged_scores[test_name]["also_reported"] = {
                        "minimum_score": new_score,
                        "source": source_url,
                    }

    return merged_scores


# ── GPA ───────────────────────────────────────────────────────────────

def _merge_gpa(extractions: list) -> Optional[dict]:
    """Take first non-empty GPA, with source."""
    for ext in extractions:
        gpa = ext.get("gpa")
        if gpa and gpa.get("minimum"):
            gpa["source"] = ext.get("url", "")
            return gpa
    return None


# ── Deadlines ─────────────────────────────────────────────────────────

def _merge_deadlines(extractions: list) -> list:
    """Union of all deadlines, deduplicate by type+date."""
    all_deadlines = []
    seen = set()

    for ext in extractions:
        source = ext.get("url", "")
        for dl in ext.get("deadlines", []):
            key = f"{dl.get('type', '').lower()}|{dl.get('date', '')}"
            if key not in seen:
                seen.add(key)
                dl_copy = dict(dl)
                dl_copy["source"] = source
                all_deadlines.append(dl_copy)

    return all_deadlines


# ── Fees ──────────────────────────────────────────────────────────────

def _merge_fees(extractions: list) -> Optional[dict]:
    """Merge fee information from multiple pages."""
    merged = {}

    for ext in extractions:
        fee = ext.get("application_fee")
        if not fee:
            continue

        source = ext.get("url", "")
        for key in ["amount", "resident", "non_resident", "details"]:
            if fee.get(key) and key not in merged:
                merged[key] = fee[key]
                merged.setdefault("source", source)

    return merged if merged else None


# ── Documents ─────────────────────────────────────────────────────────

def _merge_documents(extractions: list) -> list:
    """Union of all required documents, deduplicate."""
    seen_docs = set()
    merged = []

    for ext in extractions:
        source = ext.get("url", "")
        for doc in ext.get("documents_required", []):
            doc_name = doc.get("document", "").lower()
            if doc_name not in seen_docs:
                seen_docs.add(doc_name)
                doc_copy = dict(doc)
                doc_copy["source"] = source
                merged.append(doc_copy)

    return merged


# ── Work Experience ───────────────────────────────────────────────────

def _merge_work_experience(extractions: list) -> Optional[dict]:
    """Take first non-empty work experience requirement."""
    for ext in extractions:
        we = ext.get("work_experience")
        if we:
            we["source"] = ext.get("url", "")
            return we
    return None


# ── English Proficiency ───────────────────────────────────────────────

def _merge_english_proficiency(extractions: list) -> Optional[str]:
    """Take the longest English proficiency block (most detailed)."""
    blocks = [
        e.get("english_proficiency", "")
        for e in extractions
        if e.get("english_proficiency")
    ]
    if not blocks:
        return None
    return max(blocks, key=len)


# ── Additional Requirements ───────────────────────────────────────────

def _merge_additional(extractions: list) -> list:
    """Union of additional requirements, deduplicate by type."""
    seen = set()
    merged = []

    for ext in extractions:
        for req in ext.get("additional_requirements", []):
            req_type = req.get("type", "").lower()
            if req_type not in seen:
                seen.add(req_type)
                merged.append(req)

    return merged


# ── Key Sections ──────────────────────────────────────────────────────

def _merge_sections(extractions: list) -> list:
    """Union of key sections, deduplicate by heading."""
    seen_headings = set()
    merged = []

    for ext in extractions:
        source = ext.get("url", "")
        for sec in ext.get("key_sections", []):
            heading = sec.get("heading", "").lower().strip()
            if heading not in seen_headings:
                seen_headings.add(heading)
                sec_copy = dict(sec)
                sec_copy["source"] = source
                merged.append(sec_copy)

    return merged


# ── Tables ────────────────────────────────────────────────────────────

def _merge_tables(extractions: list) -> list:
    """Collect all relevant tables."""
    all_tables = []
    for ext in extractions:
        tables = ext.get("tables", [])
        if tables:
            all_tables.extend(tables)
    return all_tables
