import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Depends

from app.api.hot import router as hot_router
from app.api.sources import router as sources_router, directory_router
from app.api.search import router as search_router
from app.api.history import router as history_router
from app.api.ai import router as ai_router
from app.api.trends import router as trends_router
from app.api.recommend import router as recommend_router
from app.api.ai_config import router as ai_config_router
from app.api.logs import router as logs_router
from app.api.briefings import router as briefings_router
from app.api.chat import router as chat_router
from app.api.kb import router as kb_router
from app.api.share import router as share_router
from app.api.auth import require_admin
from app.db.database import async_session
from app.models.source import Source
from app.scheduler.jobs import scheduler, setup_scheduler
from app.services.collector import load_source_configs, collect_source, enrich_keywords

from sqlalchemy import select

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

async def seed_sources():
    configs = load_source_configs()
    async with async_session() as session:
        for config in configs:
            result = await session.execute(
                select(Source).where(Source.name == config.name)
            )
            source = result.scalar_one_or_none()
            if not source:
                session.add(Source(
                    name=config.name,
                    display_name=config.display_name,
                    category=config.category,
                    type=config.type,
                    route=getattr(config, "route", ""),
                    url=getattr(config, "url", ""),
                    schedule=config.schedule,
                    max_items=config.max_items,
                    status="pending",
                ))
        await session.commit()
    logger.info("Checked %d preset sources", len(configs))


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    logger.info("Starting NewsHub...")
    await seed_sources()
    await setup_scheduler()
    scheduler.start()
    logger.info("Scheduler started with %d jobs", len(scheduler.get_jobs()))
    yield
    # Shutdown
    scheduler.shutdown()
    logger.info("Scheduler shut down")


app = FastAPI(
    title="NewsHub API",
    description="多源热点信息聚合系统",
    version="0.1.0",
    lifespan=lifespan,
)

app.include_router(directory_router)
app.include_router(hot_router)
app.include_router(sources_router, dependencies=[Depends(require_admin)])
app.include_router(search_router)
app.include_router(history_router)
app.include_router(ai_router, dependencies=[Depends(require_admin)])
app.include_router(trends_router)
app.include_router(recommend_router)
app.include_router(ai_config_router, dependencies=[Depends(require_admin)])
app.include_router(logs_router, dependencies=[Depends(require_admin)])
app.include_router(briefings_router, dependencies=[Depends(require_admin)])
app.include_router(chat_router, dependencies=[Depends(require_admin)])
app.include_router(kb_router, dependencies=[Depends(require_admin)])
app.include_router(share_router)


@app.get("/api/health")
async def health():
    return {"status": "ok"}


@app.post("/api/collect", dependencies=[Depends(require_admin)])
async def trigger_collect():
    """Manually trigger collection for all sources."""
    async with async_session() as session:
        names = (await session.scalars(select(Source.name).where(Source.status != "disabled"))).all()
    results = {}
    for name in names:
        try:
            count = await collect_source(name)
            results[name] = {"status": "ok", "items": count}
        except Exception as e:
            results[name] = {"status": "error", "message": str(e)}
    return results


@app.post("/api/enrich-keywords", dependencies=[Depends(require_admin)])
async def trigger_enrich_keywords(
    limit: int = 50,
):
    """Manually trigger AI keyword extraction for items that lack keywords."""
    return await enrich_keywords(limit=limit)


@app.post("/api/test-content-service", dependencies=[Depends(require_admin)])
async def test_content_service(
    source: str = "thepaper",
    limit: int = 5,
):
    """Test endpoint: retrieve cleaned content and optionally run Map-Reduce."""
    from app.services.content_service import retrieve_contents

    items = await retrieve_contents(source=source, limit=limit)
    return {
        "count": len(items),
        "items": [
            {
                "id": it.id,
                "title": it.title,
                "source": it.source,
                "content_preview": it.content[:300] if it.content else "",
                "content_length": len(it.content),
            }
            for it in items
        ],
    }


@app.post("/api/test-map-reduce", dependencies=[Depends(require_admin)])
async def test_map_reduce(
    source: str = "thepaper",
    limit: int = 10,
):
    """Test endpoint: run Map-Reduce summarization on recent items."""
    from app.services.content_service import retrieve_contents
    from app.services.ai.map_reduce_summarizer import map_reduce_summarize

    items = await retrieve_contents(source=source, limit=limit)
    if not items:
        return {"error": "No items found", "briefing": ""}

    briefing = await map_reduce_summarize(items)
    return {
        "source": source,
        "item_count": len(items),
        "briefing": briefing,
    }
