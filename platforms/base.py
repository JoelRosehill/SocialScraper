import logging
from dataclasses import dataclass, field
from typing import Optional

import requests
from bs4 import BeautifulSoup

log = logging.getLogger("platform_scraper")

@dataclass
class ScrapeResult:
    platform: str
    username: str
    profile_url: str
    avatar_url: Optional[str] = None
    avatar_bytes: Optional[bytes] = None
    display_name: Optional[str] = None
    bio: Optional[str] = None
    followers: Optional[int] = None
    following: Optional[int] = None
    error: Optional[str] = None

class PlatformScraper:
    platform: str = "generic"

    def __init__(
        self,
        session: requests.Session | None = None,
        headless: bool = False,
        cookies: dict[str, str] | None = None,
    ):
        self.session = session or requests.Session()
        self.headless = headless
        if cookies:
            for name, value in cookies.items():
                self.session.cookies.set(name, value)
        self._playwright = None
        self._browser = None

    def _ensure_browser(self):
        if not self._browser and self.headless:
            from playwright.sync_api import sync_playwright
            self._playwright = sync_playwright().start()
            self._browser = self._playwright.chromium.launch(headless=True)

    def close(self):
        if self._browser:
            self._browser.close()
        if self._playwright:
            self._playwright.stop()

    def resolve_profile_url(self, username: str) -> str:
        raise NotImplementedError

    def extract_avatar(self, html: str, base_url: str) -> str | None:
        soup = BeautifulSoup(html, "html.parser")
        og = soup.find("meta", property="og:image")
        if og and og.get("content"):
            from urllib.parse import urljoin
            return urljoin(base_url, og["content"])
        tw = soup.find("meta", attrs={"name": "twitter:image"})
        if tw and tw.get("content"):
            from urllib.parse import urljoin
            return urljoin(base_url, tw["content"])
        for script in soup.find_all("script", type="application/ld+json"):
            import json
            raw = script.string
            if not raw:
                continue
            try:
                data = json.loads(raw)
            except json.JSONDecodeError:
                continue
            def walk(node):
                if isinstance(node, dict):
                    img = node.get("image")
                    if isinstance(img, str):
                        return img
                    if isinstance(img, dict):
                        return img.get("contentUrl") or img.get("url")
                    for v in node.values():
                        r = walk(v)
                        if r:
                            return r
                elif isinstance(node, list):
                    for item in node:
                        r = walk(item)
                        if r:
                            return r
                return None
            url = walk(data)
            if url:
                from urllib.parse import urljoin
                return urljoin(base_url, url)
        img = soup.find("img", class_=lambda c: c and any(
            x in (c or "").split() for x in
            ["profile-photo", "avatar", "profile-pic", "user-pic", "profile-picture"]
        ))
        if img and img.get("src"):
            from urllib.parse import urljoin
            return urljoin(base_url, img["src"])
        return None

    def render_js_page(self, url: str, timeout: int = 15) -> str:
        self._ensure_browser()
        if not self._browser:
            log.warning("Headless browser not available for JS-rendered page")
            resp = self.session.get(url, timeout=timeout)
            resp.raise_for_status()
            return resp.text
        page = self._browser.new_page()
        try:
            page.goto(url, timeout=timeout * 1000, wait_until="networkidle")
            html = page.content()
            return html
        finally:
            page.close()

    def scrape(self, username: str, auth_token: str | None = None) -> ScrapeResult:
        raise NotImplementedError
