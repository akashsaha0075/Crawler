from setuptools import setup, find_packages

setup(
    name="uni_scraper",
    version="2.0.0",
    description="Universal university website scraper with focused crawler",
    packages=find_packages(),
    python_requires=">=3.9",
    install_requires=[
        "playwright>=1.40.0",
        "beautifulsoup4>=4.12.0",
        "lxml>=5.0.0",
        "playwright-stealth>=1.0.6",
    ],
)
