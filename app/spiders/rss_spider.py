import logging

import feedparser
import httpx

from app.services.article_media import feed_attachments
from app.spiders.base import BaseSpider, SourceConfig, SpiderItem

logger = logging.getLogger(__name__)


class RSSSpider(BaseSpider):
    """Generic spider for fetching and parsing RSS/Atom feeds."""

    def __init__(self, source_config: SourceConfig, rsshub_url: str):
        super().__init__(source_config, rsshub_url)
        if source_config.url:
            self.feed_url = source_config.url
        else:
            self.feed_url = f"{rsshub_url.rstrip('/')}{source_config.route}"

    async def fetch(self) -> list[SpiderItem]:
        try:
            async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
                response = await client.get(self.feed_url)
                response.raise_for_status()
        except httpx.HTTPError as e:
            logger.error("Failed to fetch RSS feed for %s: %s", self.config.name, e)
            raise

        feed = feedparser.parse(response.text)

        if feed.bozo and not feed.entries:
            logger.warning("Malformed feed for %s: %s", self.config.name, feed.bozo_exception)
            raise ValueError("订阅内容无法解析为 RSS 或 Atom")

        items: list[SpiderItem] = []
        max_items = self.config.max_items

        for idx, entry in enumerate(feed.entries[:max_items]):
            title = entry.get("title", "").strip()
            link = entry.get("link", "").strip()

            if not title or not link.lower().startswith(("http://", "https://")):
                continue

            content = next(
                (part.value for part in entry.get("content", [])
                 if part.get("type", "").startswith("text/") and part.get("value")),
                "",
            )
            items.append(
                SpiderItem(
                    title=title,
                    url=link,
                    rank=idx + 1,
                    hot_value=self._extract_hot_value(entry),
                    raw_data={
                        "summary": entry.get("summary", ""),
                        "content": content,
                        "media": feed_attachments(entry),
                        "published": entry.get("published", ""),
                        "author": entry.get("author", ""),
                    },
                )
            )

        logger.info("Fetched %d items from %s", len(items), self.config.name)
        return items

    def _extract_hot_value(self, entry: dict) -> str | None:
        """Try to extract hot value from feed entry metadata."""
        # Some RSSHub feeds put hot value in custom fields
        for key in ("slash_comments", "comments", "score"):
            if key in entry:
                return str(entry[key])
        return None
