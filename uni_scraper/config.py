"""
Configuration for uni_scraper v2 (with focused crawler).
"""

CONFIG = {
    # Browser
    "headless": True,
    "timeout": 30000,
    "scroll_to_bottom": True,
    "scroll_pause": 1.0,
    "scroll_steps": 5,

    # Rate limiting
    "request_delay": 2,

    # Stealth
    "use_stealth": True,

    # Crawler settings
    "max_crawl_pages": 15,   # Max pages to fetch total
    "max_crawl_depth": 2,    # How deep to follow links
    "min_link_score": 5,     # Minimum score to follow a link
    "min_content_score": 3,  # Minimum keyword hits to consider page relevant

    # Output
    "output_path": "output/",
    "pretty_json": True,

    # User agent
    "user_agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
}
