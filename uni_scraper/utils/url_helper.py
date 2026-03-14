"""
url_helper.py - URL validation, normalization, and resolution.
"""

from urllib.parse import urljoin, urlparse, urlunparse


def is_valid_url(url: str) -> bool:
    """Check if a string is a valid HTTP/HTTPS URL."""
    try:
        result = urlparse(url)
        return result.scheme in ("http", "https") and bool(result.netloc)
    except Exception:
        return False


def resolve_url(base_url: str, relative_url: str) -> str:
    """
    Resolve a relative URL against a base URL.

    >>> resolve_url("https://mit.edu/page", "/about")
    'https://mit.edu/about'
    >>> resolve_url("https://mit.edu/dir/page", "doc.pdf")
    'https://mit.edu/dir/doc.pdf'
    """
    if not relative_url:
        return base_url
    if relative_url.startswith(("http://", "https://")):
        return relative_url
    if relative_url.startswith("//"):
        scheme = urlparse(base_url).scheme
        return f"{scheme}:{relative_url}"
    return urljoin(base_url, relative_url)


def normalize_url(url: str) -> str:
    """Remove fragments, lowercase scheme/host, strip trailing slash."""
    p = urlparse(url)
    return urlunparse((
        p.scheme.lower(),
        p.netloc.lower(),
        p.path.rstrip("/") or "/",
        p.params,
        p.query,
        "",
    ))


def get_domain(url: str) -> str:
    """Extract domain from a URL."""
    return urlparse(url).netloc


def is_pdf_url(url: str) -> bool:
    return urlparse(url).path.lower().endswith(".pdf")


def is_image_url(url: str) -> bool:
    exts = (".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".tiff")
    return urlparse(url).path.lower().endswith(exts)
