import trafilatura
from bs4 import BeautifulSoup

def extract_article(url: str, html: str) -> dict:
    # title
    soup = BeautifulSoup(html, "html.parser")
    title = soup.title.string.strip() if soup.title and soup.title.string else url

    # main text
    downloaded = trafilatura.extract(html, include_comments=False, include_tables=False, favor_recall=True)
    text = downloaded or ""
    return {
        "url": url,
        "title": title,
        "text": text,
        "source": host_from_url(url),
    }

def host_from_url(url: str) -> str:
    try:
        from urllib.parse import urlparse
        return urlparse(url).netloc
    except Exception:
        return "unknown"