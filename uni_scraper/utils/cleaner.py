"""
cleaner.py - Text cleaning and normalization.
"""

import re
import unicodedata


def clean_text(text: str) -> str:
    """Clean extracted text: fix encoding, collapse whitespace."""
    if not text:
        return ""

    text = unicodedata.normalize("NFKD", text)

    # Common encoding artifacts
    _map = {
        "\u00a0": " ", "\u200b": "", "\u200c": "", "\u200d": "",
        "\ufeff": "", "\u2028": "\n", "\u2029": "\n",
        "\u2013": "-", "\u2014": "-",
        "\u2018": "'", "\u2019": "'",
        "\u201c": '"', "\u201d": '"',
        "\u2026": "...",
    }
    for old, new in _map.items():
        text = text.replace(old, new)

    # Remove control chars except \n \t
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text)

    # Collapse whitespace
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r"^\s+$", "", text, flags=re.M)

    lines = [line.strip() for line in text.split("\n")]
    return "\n".join(lines).strip()


def remove_boilerplate(text: str) -> str:
    """Strip common cookie/footer/nav/consent boilerplate from extracted text."""
    # Line-level patterns (remove entire lines matching these)
    line_patterns = [
        r"(?i)accept\s+(?:all\s+)?cookies?.*",
        r"(?i)we\s+use\s+cookies.*",
        r"(?i)this\s+(?:site|website)\s+uses\s+cookies.*",
        r"(?i)©\s*\d{4}.*",
        r"(?i)all\s+rights\s+reserved.*",
        r"(?i)skip\s+to\s+(?:main\s+)?content",
        r"(?i)toggle\s+(?:navigation|menu)",
        r"(?i)back\s+to\s+top",
        r"(?i)subscribe\s+to\s+(?:our\s+)?newsletter.*",
        r"(?i)strictly\s+necessary\s+cookies?.*",
        r"(?i)analytics?\s+cookies?.*",
        r"(?i)functional\s+cookies?.*",
        r"(?i)marketing\s+cookies?.*",
        r"(?i)personalization\s+storage.*",
        r"(?i)security\s+storage.*",
        r"(?i)ad\s+personalization.*",
        r"(?i)ad\s+user\s+data.*",
        r"(?i)your\s+privacy\s+settings?.*",
        r"(?i)gpc\s+detected.*",
        r"(?i)global\s+privacy\s+control.*",
        r"(?i)manage\s+(?:cookie|consent)\s+preferences?.*",
        r"(?i)(?:enable|disable)\s+(?:all\s+)?cookies?.*",
    ]
    for p in line_patterns:
        text = re.sub(p, "", text, flags=re.MULTILINE)

    # Remove multi-line cookie explanation blocks
    # These typically explain what cookies do, how they track, etc.
    cookie_block = re.compile(
        r"(?i)(?:these\s+cookies\s+are\s+essential|"
        r"cookies\s+that\s+allow|"
        r"maintain\s+user\s+state|"
        r"enable\s+navigation\s+through|"
        r"verify\s+user\s+identity|"
        r"protect\s+website\s+data|"
        r"detect\s+and\s+prevent\s+fraud|"
        r"distribute\s+traffic\s+across|"
        r"improve\s+your\s+(?:experience|browsing)|"
        r"understanding\s+your\s+preferences\s+and\s+analyzing)"
        r"[^\n]*",
        re.MULTILINE
    )
    text = cookie_block.sub("", text)

    return re.sub(r"\n{3,}", "\n\n", text).strip()


def truncate_text(text: str, max_length: int = 5000) -> str:
    """Truncate preserving word boundaries."""
    if len(text) <= max_length:
        return text
    t = text[:max_length]
    pos = t.rfind(" ")
    if pos > max_length * 0.8:
        t = t[:pos]
    return t + "..."
