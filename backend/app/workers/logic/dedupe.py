from urllib.parse import urlparse, urlunparse

def canonicalize_url(url: str) -> str:
    try:
        parsed = urlparse(url)
        clean = parsed._replace(query="", fragment="")
        return urlunparse(clean)
    except Exception:
        return url