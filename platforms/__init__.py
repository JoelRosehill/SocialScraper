from .base import PlatformScraper, ScrapeResult
from .facebook import FacebookScraper
from .instagram import InstagramScraper
from .tiktok import TikTokScraper

REGISTRY: dict[str, type[PlatformScraper]] = {
    "facebook": FacebookScraper,
    "instagram": InstagramScraper,
    "tiktok": TikTokScraper,
}

def get_scraper(platform: str) -> type[PlatformScraper] | None:
    return REGISTRY.get(platform.lower())

def list_platforms() -> list[str]:
    return list(REGISTRY.keys())
