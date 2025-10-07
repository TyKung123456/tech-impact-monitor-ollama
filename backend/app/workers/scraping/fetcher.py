import logging
from typing import Dict

import httpx

try:
    import cloudscraper  # type: ignore
except ImportError:  # pragma: no cover - optional dependency
    cloudscraper = None

logger = logging.getLogger(__name__)

DEFAULT_HEADERS: Dict[str, str] = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}

_FALLBACK_STATUS_CODES = {403, 429, 503}


def _fetch_with_cloudscraper(url: str, headers: Dict[str, str], timeout: int) -> str | None:
    """Attempt to fetch a URL with cloudscraper, returning HTML text on success."""
    if cloudscraper is None:
        return None

    try:
        scraper = cloudscraper.create_scraper()
        response = scraper.get(url, headers=headers, timeout=timeout)
        response.raise_for_status()
        return response.text
    except Exception as exc:
        logger.warning("Cloudscraper fallback failed for %s: %s", url, exc)
        return None


def fetch_html(url: str, timeout: int = 30) -> str:
    headers = dict(DEFAULT_HEADERS)
    with httpx.Client(headers=headers, follow_redirects=True, timeout=timeout) as client:
        try:
            response = client.get(url)
            response.raise_for_status()
            return response.text
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            if status in _FALLBACK_STATUS_CODES:
                fallback = _fetch_with_cloudscraper(url, headers, timeout)
                if fallback is not None:
                    logger.info("Fetched %s via Cloudscraper fallback after status %s", url, status)
                    return fallback
            raise
        except httpx.RequestError:
            fallback = _fetch_with_cloudscraper(url, headers, timeout)
            if fallback is not None:
                logger.info("Fetched %s via Cloudscraper fallback after request error", url)
                return fallback
            raise
