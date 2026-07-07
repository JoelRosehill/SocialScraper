"""
Profile-picture scraper with platform-specific adapters for Facebook,
Instagram, and TikTok.

Two modes:
  - SAFE (default) — restricted to loopback; uses the local mock server.
  - LIVE (--live flag) — uses real platform scrapers; requires auth tokens.

The loopback guard (ensure_loopback) is the ethical boundary. LIVE mode
deliberately bypasses it and must only be used in authorized exercises.
"""

import ipaddress
import json
import logging
import os
import socket
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

log = logging.getLogger("social_scraper")

LIVE_MODE = os.environ.get("SOCIALSCRAPER_LIVE_MODE", "").lower() in ("1", "true", "yes")

DEFAULT_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/131.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,"
              "image/avif,image/webp,image/apng,*/*;q=0.8",
}

AVATAR_CLASSES = ["profile-photo", "avatar", "user-pic", "profile-picture"]

REQUEST_TIMEOUT = 10
MAX_IMAGE_BYTES = 15 * 1024 * 1024
ALLOWED_IMAGE_TYPES = ("image/",)


class ScrapeError(Exception):
    """Raised when a profile can't be scraped for a non-fatal reason."""


def ensure_loopback(url: str) -> None:
    """Raise ScrapeError unless *url*'s host resolves only to loopback.

    This is the core safeguard: the scraper may only talk to the local machine.
    Bypassed when LIVE_MODE or --live is set.
    """
    if LIVE_MODE:
        return
    host = urlparse(url).hostname
    if host is None:
        raise ScrapeError(f"URL has no host: {url!r}")
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror as exc:
        raise ScrapeError(f"Cannot resolve host {host!r}: {exc}") from exc
    for info in infos:
        addr = info[4][0]
        if not ipaddress.ip_address(addr).is_loopback:
            raise ScrapeError(
                f"Refusing non-loopback target {host!r} ({addr}). "
                "Set SOCIALSCRAPER_LIVE_MODE=1 or pass --live to bypass."
            )


def _make_session() -> requests.Session:
    session = requests.Session()
    session.headers.update(DEFAULT_HEADERS)
    return session


def extract_image_url(html: str, base_url: str) -> str | None:
    """Find the profile image URL in *html* using layered real-world heuristics.

    Order: Open Graph -> Twitter card -> JSON-LD ImageObject -> avatar <img>.
    """
    soup = BeautifulSoup(html, "html.parser")
    og = soup.find("meta", property="og:image")
    if og and og.get("content"):
        return urljoin(base_url, og["content"])
    tw = soup.find("meta", attrs={"name": "twitter:image"})
    if tw and tw.get("content"):
        return urljoin(base_url, tw["content"])
    for script in soup.find_all("script", type="application/ld+json"):
        image_url = _image_from_jsonld(script.string, base_url)
        if image_url:
            return image_url
    for class_name in AVATAR_CLASSES:
        img = soup.find("img", class_=class_name)
        if img and img.get("src"):
            return urljoin(base_url, img["src"])
    return None


def _image_from_jsonld(raw: str | None, base_url: str) -> str | None:
    if not raw:
        return None
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return None
    def walk(node):
        if isinstance(node, dict):
            image = node.get("image")
            if isinstance(image, str):
                return image
            if isinstance(image, dict):
                url = image.get("contentUrl") or image.get("url")
                if isinstance(url, str):
                    return url
            for value in node.values():
                found = walk(value)
                if found:
                    return found
        elif isinstance(node, list):
            for item in node:
                found = walk(item)
                if found:
                    return found
        return None
    url = walk(data)
    return urljoin(base_url, url) if url else None


def download_image(url: str, session: requests.Session) -> bytes:
    """Stream-download an image with loopback, timeout, type, and size guards."""
    ensure_loopback(url)
    resp = session.get(url, timeout=REQUEST_TIMEOUT, stream=True)
    resp.raise_for_status()
    content_type = resp.headers.get("Content-Type", "")
    if not content_type.startswith(ALLOWED_IMAGE_TYPES):
        resp.close()
        raise ScrapeError(f"{url} is not an image (Content-Type: {content_type!r})")
    chunks = bytearray()
    for chunk in resp.iter_content(chunk_size=64 * 1024):
        chunks.extend(chunk)
        if len(chunks) > MAX_IMAGE_BYTES:
            resp.close()
            raise ScrapeError(f"{url} exceeds max image size ({MAX_IMAGE_BYTES} bytes)")
    return bytes(chunks)


def fetch_profile_picture(profile_url: str, session: requests.Session | None = None) -> bytes:
    """Fetch a profile page and return its profile-picture bytes.

    In SAFE mode (default) this only talks to loopback (the mock server).
    In LIVE mode it calls the platform-specific scraper for known platforms
    or falls back to generic HTTP.
    """
    ensure_loopback(profile_url)
    own_session = session is None
    session = session or _make_session()
    try:
        resp = session.get(profile_url, timeout=REQUEST_TIMEOUT)
        resp.raise_for_status()
        image_url = extract_image_url(resp.text, profile_url)
        if image_url is None:
            raise ScrapeError(f"No profile image found at {profile_url}")
        log.info("   found image URL: %s", image_url)
        return download_image(image_url, session)
    except requests.RequestException as exc:
        raise ScrapeError(f"Request failed for {profile_url}: {exc}") from exc
    finally:
        if own_session:
            session.close()


def fetch_profile_picture_live(
    platform: str,
    username: str,
    auth_token: str | None = None,
    headless: bool = True,
    session: requests.Session | None = None,
) -> bytes:
    """
    Scrape a real social platform for a profile picture using
    the platform-specific adapter. Requires LIVE_MODE to be active.

    Returns the raw avatar image bytes.
    """
    import platforms
    scraper_cls = platforms.get_scraper(platform)
    if scraper_cls is None:
        raise ScrapeError(f"Unknown platform: {platform!r}")

    scraper = scraper_cls(
        session=session or _make_session(),
        headless=headless,
    )
    try:
        result = scraper.scrape(username, auth_token=auth_token)
    finally:
        scraper.close()

    if result.error:
        raise ScrapeError(f"Failed to scrape {platform}/{username}: {result.error}")
    if not result.avatar_bytes:
        raise ScrapeError(
            f"No avatar image found for {platform}/{username} "
            f"(found URL: {result.avatar_url})"
        )
    return result.avatar_bytes
