import importlib
import inspect
import logging
from datetime import datetime, timezone
from pathlib import Path

import yaml
from sqlalchemy import select, and_, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db.database import async_session
from app.models.hot_item import HotItem
from app.models.source import Source
from app.spiders.base import SourceConfig, SpiderItem
from app.spiders.rss_spider import RSSSpider

logger = logging.getLogger(__name__)

SOURCES_YAML = Path(__file__).parent.parent / "spiders" / "sources.yaml"


def load_source_configs() -> list[SourceConfig]:
    """Load source configurations from sources.yaml (used for seeding only)."""
    with open(SOURCES_YAML, encoding="utf-8") as f:
        data = yaml.safe_load(f)

    sources = []
    for item in data.get("sources", []):
        sources.append(SourceConfig(**item))
    return sources


def _source_to_config(source: Source) -> SourceConfig:
    """Convert a DB Source model to a SourceConfig dataclass."""
    return SourceConfig(
        name=source.name,
        display_name=source.display_name,
        category=source.category,
        type=source.type or "rsshub",
        route=source.route or "",
        url=source.url or "",
        schedule=source.schedule or "*/10 * * * *",
        max_items=source.max_items or 30,
    )


def create_spider(config: SourceConfig, rsshub_url: str):
    """Create the appropriate spider based on source type."""
    if config.type in ("rsshub", "rss"):
        return RSSSpider(config, rsshub_url)
    if config.type == "custom":
        return _load_custom_spider(config, rsshub_url)
    raise ValueError(f"Unknown spider type: {config.type}")


def _load_custom_spider(config: SourceConfig, rsshub_url: str):
    """Dynamically load a custom spider by source name convention."""
    module_path = f"app.spiders.custom.{config.name}_spider"
    try:
        module = importlib.import_module(module_path)
    except ModuleNotFoundError:
        raise ValueError(
            f"Custom spider module not found: {module_path}. "
            f"Create app/spiders/custom/{config.name}_spider.py"
        )

    from app.spiders.base import BaseSpider
    spider_class = None
    for _, obj in inspect.getmembers(module, inspect.isclass):
        if issubclass(obj, BaseSpider) and obj is not BaseSpider:
            spider_class = obj
            break

    if spider_class is None:
        raise ValueError(
            f"No BaseSpider subclass found in {module_path}"
        )

    return spider_class(config, rsshub_url)


async def collect_source(source_name: str) -> int:
    """Collect data from a single source (by name) and save to database.

    Reads full configuration from DB. Returns the number of newly inserted items.
    """
    async with async_session() as session:
        result = await session.execute(
            select(Source).where(Source.name == source_name)
        )
        source = result.scalar_one_or_none()

    if not source or source.status == "disabled":
        logger.info("Skipping missing or disabled source %s", source_name)
        return 0

    source_config = _source_to_config(source)
    spider = create_spider(source_config, settings.rsshub_url)

    try:
        items = await spider.fetch()
    except Exception:
        logger.exception("Error fetching source %s", source_config.name)
        raise

    if not items:
        logger.warning("No items fetched for %s", source_name)
        return 0

    count = 0

    async with async_session() as session:
        source = await session.scalar(select(Source).where(Source.name == source_name).with_for_update())
        if not source or source.status == "disabled":
            return 0
        collected_at = datetime.now(timezone.utc)
        count = await _save_items(session, source_config, items, collected_at)
        source.last_collected_at = collected_at
        source.status = "active"
        await session.flush()
        await session.execute(text("""
            INSERT INTO hourly_observations (item_id, hour)
            SELECT id, date_trunc('hour', collected_at) FROM hot_items
            WHERE source = :source AND collected_at = :collected_at
            ON CONFLICT DO NOTHING
        """), {"source": source_name, "collected_at": collected_at})
        await session.commit()

    # Generate AI keywords for new items (best-effort, non-blocking failures)
    if count > 0:
        try:
            await enrich_keywords(source_name=source_name, collected_at=collected_at)
        except Exception:
            logger.warning("AI keyword enrichment failed for %s, skipping", source_name)

        try:
            await _enrich_embeddings(source_name, collected_at)
        except Exception:
            logger.warning("Embedding enrichment failed for %s, skipping", source_name)

    logger.info("Saved %d items for %s", count, source_name)
    return count


async def _save_items(
    session: AsyncSession,
    config: SourceConfig,
    items: list[SpiderItem],
    collected_at: datetime,
) -> int:
    """Save spider items to database with dedup logic."""
    count = 0

    for item in items:
        # Keep one entry per source and URL for each UTC calendar day.
        existing = await session.execute(
            select(HotItem).where(
                and_(
                    HotItem.source == config.name,
                    HotItem.url == item.url,
                    HotItem.collected_at >= collected_at.replace(
                        hour=0, minute=0, second=0, microsecond=0
                    ),
                )
            ).order_by(HotItem.id.desc()).limit(1)
        )
        existing_item = existing.scalar_one_or_none()

        if existing_item:
            existing_item.rank = item.rank
            existing_item.hot_value = item.hot_value
            existing_item.collected_at = collected_at
            if item.raw_data:
                existing_item.raw_data = {
                    **(existing_item.raw_data or {}),
                    **{key: value for key, value in item.raw_data.items() if value},
                }
        else:
            new_item = HotItem(
                source=config.name,
                title=item.title,
                url=item.url,
                rank=item.rank,
                hot_value=item.hot_value,
                category=config.category,
                raw_data=item.raw_data,
                collected_at=collected_at,
            )
            session.add(new_item)
            count += 1

    return count


async def enrich_keywords(
    *, source_name: str | None = None, collected_at: datetime | None = None,
    limit: int | None = None,
) -> dict[str, int]:
    """Release the DB connection while waiting for the keyword provider."""
    from app.services.ai.keyword_extractor import extract_keywords

    query = select(HotItem.id, HotItem.title).where(HotItem.keywords.is_(None))
    if source_name is not None:
        query = query.where(HotItem.source == source_name, HotItem.collected_at == collected_at)
        query = query.order_by(HotItem.rank.asc().nullslast())
    else:
        query = query.order_by(HotItem.collected_at.desc())
    async with async_session() as session:
        items = (await session.execute(query.limit(limit))).all()

    success = errors = 0
    for item in items:
        try:
            keywords = await extract_keywords(item.title)
            async with async_session.begin() as session:
                await session.execute(
                    update(HotItem).where(HotItem.id == item.id, HotItem.keywords.is_(None))
                    .values(keywords=keywords)
                )
            success += 1
        except Exception:
            errors += 1
            logger.debug("Keyword extraction failed for item %d", item.id, exc_info=True)
    return {"total": len(items), "success": success, "errors": errors}


async def _enrich_embeddings(source_name: str, collected_at: datetime) -> None:
    from app.services.ai.embedder import get_embeddings_batch
    from app.services.kb_service import build_embedding_text

    query = select(
        HotItem.id, HotItem.title, HotItem.summary,
        HotItem.raw_data["summary"].as_string().label("raw_summary"),
    ).where(
        HotItem.source == source_name, HotItem.collected_at == collected_at,
        HotItem.embedding.is_(None),
    )
    async with async_session() as session:
        items = (await session.execute(query)).all()

    if not items:
        return
    texts = [build_embedding_text(item.title, item.raw_summary or item.summary) for item in items]
    embeddings = await get_embeddings_batch(texts)
    async with async_session.begin() as session:
        for item, embedding in zip(items, embeddings, strict=True):
            await session.execute(
                update(HotItem).where(HotItem.id == item.id, HotItem.embedding.is_(None))
                .values(embedding=embedding)
            )
    logger.info("Generated embeddings for %d items from %s", len(items), source_name)
