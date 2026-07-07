import logging
import re
from typing import Optional
from urllib.parse import urljoin

import requests

from .base import PlatformScraper, ScrapeResult

log = logging.getLogger("platform.facebook")

class FacebookScraper(PlatformScraper):
    platform = "Facebook"
    BASE_URL = "https://www.facebook.com"

    def resolve_profile_url(self, username: str) -> str:
        return f"{self.BASE_URL}/{username.strip('/')}"

    def scrape(self, username: str, auth_token: str | None = None) -> ScrapeResult:
        profile_url = self.resolve_profile_url(username)
        result = ScrapeResult(platform=self.platform, username=username, profile_url=profile_url)

        if auth_token:
            self.session.cookies.set("c_user", "", domain=".facebook.com")
            self.session.headers.update({"Authorization": f"Bearer {auth_token}"})

        self.session.headers.update({
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.5",
        })

        try:
            html = self.render_js_page(profile_url) if self.headless else self._fetch_static(profile_url)
        except requests.RequestException as exc:
            result.error = f"HTTP request failed: {exc}"
            return result

        avatar_url = self.extract_avatar(html, profile_url)
        result.avatar_url = avatar_url

        name_match = re.search(r'<title>(.*?)\s*[|].*?Facebook', html, re.IGNORECASE)
        if name_match:
            result.display_name = name_match.group(1).strip()

        follower_match = re.search(
            r'(\d[\d,.]*[KM]?)\s*followers?',
            html, re.IGNORECASE
        )
        if follower_match:
            result.followers = self._parse_count(follower_match.group(1))

        bio_match = re.search(
            r'<meta[^>]*name="description"[^>]*content="([^"]*)"',
            html, re.IGNORECASE
        )
        if bio_match:
            result.bio = bio_match.group(1).strip()

        if avatar_url:
            try:
                resp = self.session.get(avatar_url, timeout=10, stream=True)
                resp.raise_for_status()
                if resp.headers.get("Content-Type", "").startswith("image/"):
                    result.avatar_bytes = b"".join(
                        chunk for chunk in resp.iter_content(64 * 1024)
                    )
            except requests.RequestException as exc:
                log.warning("Failed to download avatar from %s: %s", avatar_url, exc)

        return result

    def _fetch_static(self, url: str) -> str:
        resp = self.session.get(url, timeout=15)
        resp.raise_for_status()
        return resp.text

    @staticmethod
    def _parse_count(text: str) -> int:
        text = text.strip().upper().replace(",", "")
        if text.endswith("K"):
            return int(float(text[:-1]) * 1000)
        elif text.endswith("M"):
            return int(float(text[:-1]) * 1_000_000)
        return int(text) if text.isdigit() else 0
