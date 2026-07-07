import json
import logging
import re
from typing import Optional
from urllib.parse import urljoin

import requests

from .base import PlatformScraper, ScrapeResult

log = logging.getLogger("platform.tiktok")

class TikTokScraper(PlatformScraper):
    platform = "TikTok"
    BASE_URL = "https://www.tiktok.com"

    def resolve_profile_url(self, username: str) -> str:
        username = username.lstrip("@")
        return f"{self.BASE_URL}/@{username}"

    def scrape(self, username: str, auth_token: str | None = None) -> ScrapeResult:
        username = username.lstrip("@")
        profile_url = self.resolve_profile_url(username)
        result = ScrapeResult(platform=self.platform, username=username, profile_url=profile_url)

        if auth_token:
            self.session.cookies.set("sessionid", auth_token, domain=".tiktok.com")

        self.session.headers.update({
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.5",
            "Referer": "https://www.tiktok.com/",
        })

        try:
            if self.headless:
                html = self.render_js_page(profile_url)
            else:
                html = self._fetch_static(profile_url)
        except requests.RequestException as exc:
            result.error = f"HTTP request failed: {exc}"
            return result

        sigi_data = self._extract_sigi_data(html)
        if sigi_data:
            user_data = sigi_data.get("UserModule", {}).get("users", {}).get(
                username, {}
            ) or sigi_data.get("user", {})
            if user_data:
                result.display_name = user_data.get("nickname") or user_data.get("uniqueId")
                result.bio = user_data.get("signature") or user_data.get("desc")
                result.avatar_url = user_data.get("avatarLarger") or user_data.get("avatarMedium") or user_data.get("avatarThumb")
                result.followers = user_data.get("followerCount")
                result.following = user_data.get("followingCount")
        else:
            result.avatar_url = self.extract_avatar(html, profile_url)

        if not result.display_name:
            name_match = re.search(
                r'<title>(.*?)\s*\(.*?\)\s*(?:TikTok|@)', html, re.IGNORECASE
            )
            if name_match:
                result.display_name = name_match.group(1).strip()
            else:
                title_match = re.search(r'<title>(.*?)<\/title>', html, re.IGNORECASE)
                if title_match:
                    result.display_name = title_match.group(1).strip()

        if result.avatar_url:
            try:
                resp = self.session.get(result.avatar_url, timeout=10, stream=True)
                resp.raise_for_status()
                if resp.headers.get("Content-Type", "").startswith("image/"):
                    result.avatar_bytes = b"".join(
                        chunk for chunk in resp.iter_content(64 * 1024)
                    )
            except requests.RequestException as exc:
                log.warning("Failed to download avatar from %s: %s", result.avatar_url, exc)

        return result

    def _fetch_static(self, url: str) -> str:
        resp = self.session.get(url, timeout=15)
        resp.raise_for_status()
        return resp.text

    @staticmethod
    def _extract_sigi_data(html: str) -> dict | None:
        match = re.search(
            r'<script[^>]*id="__NEXT_DATA__"[^>]*type="application\/json"[^>]*>({.*?})<\/script>',
            html, re.DOTALL
        )
        if match:
            try:
                return json.loads(match.group(1))
            except json.JSONDecodeError:
                pass
        match2 = re.search(
            r'<script[^>]*id="SIGI_STATE"[^>]*type="application\/json"[^>]*>({.*?})<\/script>',
            html, re.DOTALL
        )
        if match2:
            try:
                return json.loads(match2.group(1))
            except json.JSONDecodeError:
                pass
        return None
