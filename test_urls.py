"""
test_urls.py — Test URLs for uni_scraper v2 crawler.

These test the auto-discovery capability:
  Give a broad URL → system should find requirement pages.

Run:
    python test_urls.py
"""

# ═══════════════════════════════════════════════════════════════
# CRAWL TESTS — give homepage or broad URL, system finds pages
# ═══════════════════════════════════════════════════════════════

CRAWL_TESTS = [
    {
        "url": "https://admission.asu.edu",
        "program": "first-year",
        "name": "ASU — First-Year (from admissions landing page)",
        "expect": "Should discover first-year requirements page. GPA 3.00, ACT 22, SAT 1120.",
    },
    {
        "url": "https://www.hbs.edu/mba/admissions",
        "program": "mba",
        "name": "Harvard Business School — MBA (from admissions hub)",
        "expect": "Should find international applicants page. TOEFL 109, IELTS 7.5.",
    },
    {
        "url": "https://oge.mit.edu/graduate-admissions",
        "program": "graduate",
        "name": "MIT — Graduate (from grad admissions hub)",
        "expect": "Should find ELP requirements. TOEFL 100, IELTS 7.",
    },
    {
        "url": "https://kelley.iu.edu/programs/full-time-mba/admissions",
        "program": "mba",
        "name": "Indiana Kelley — MBA (from MBA admissions page)",
        "expect": "Should find TOEFL 100, IELTS 7.0, DET 130.",
    },
    {
        "url": "https://michiganross.umich.edu/graduate/full-time-mba/admissions",
        "program": "mba",
        "name": "Michigan Ross — MBA (from admissions section)",
        "expect": "Should find IELTS 7, PTE 70, DET 120. No minimum GPA.",
    },
]

# ═══════════════════════════════════════════════════════════════
# SINGLE PAGE TESTS — direct URL, no crawling needed
# ═══════════════════════════════════════════════════════════════

SINGLE_PAGE_TESTS = [
    {
        "url": "https://admission.asu.edu/apply/first-year/admission",
        "name": "ASU — Direct requirements page",
        "expect": "GPA 3.00, SAT 1120, ACT 22, fee $50/$80.",
    },
    {
        "url": "https://www.hbs.edu/mba/admissions/application-process/international-applicants",
        "name": "HBS — International applicants page",
        "expect": "TOEFL 109, IELTS 7.5, PTE 75, Duolingo 145.",
    },
    {
        "url": "https://meche.mit.edu/education/prospective-students/graduate/apply",
        "name": "MIT MechE — Graduate apply page",
        "expect": "IELTS 7.0, TOEFL 100, DET 135.",
    },
]


ALL_TESTS = {
    "crawl": CRAWL_TESTS,
    "single": SINGLE_PAGE_TESTS,
}


def print_test_urls():
    for category, tests in ALL_TESTS.items():
        print(f"\n{'=' * 60}")
        print(f"  {category.upper()} TESTS")
        print(f"{'=' * 60}")
        for i, t in enumerate(tests, 1):
            print(f"  {i}. {t['name']}")
            print(f"     URL:    {t['url']}")
            if t.get("program"):
                print(f"     Program: {t['program']}")
            print(f"     Expect: {t['expect']}")
            print()


if __name__ == "__main__":
    print_test_urls()
