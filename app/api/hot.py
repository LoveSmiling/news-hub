from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func
from sqlalchemy.orm import aliased
from sqlalchemy import true
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.models.hot_item import HotItem
from app.models.source import Source
from app.api.schemas import (
    ArticleResponse,
    GroupedHotResponse,
    HotItemResponse,
    PaginatedResponse,
)
from app.services.article_media import reader_blocks
from app.services.content_service import article_content, summary_content_hash

router = APIRouter(prefix="/api/hot", tags=["hot"])


@router.get("/items/{item_id}", response_model=ArticleResponse)
async def get_article(item_id: int, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(HotItem, Source.display_name)
        .outerjoin(Source, Source.name == HotItem.source)
        .where(HotItem.id == item_id)
    )
    row = result.one_or_none()
    if row is None:
        raise HTTPException(404, "未找到该条新闻")

    item, display_name = row
    content, kind = article_content(item.title, item.raw_data)
    details = HotItemResponse.model_validate(item).model_dump()
    if not content or item.summary_content_hash != summary_content_hash(item.title, content):
        details["summary"] = None
    return ArticleResponse(
        **details,
        source_display_name=display_name or item.source,
        content=content,
        content_kind=kind,
        blocks=reader_blocks(item.raw_data, item.url, content, kind),
    )


@router.get("", response_model=list[GroupedHotResponse])
async def get_all_hot(
    category: str | None = Query(None, description="Filter by category"),
    db: AsyncSession = Depends(get_db),
):
    """Get the latest hot items grouped by source."""
    latest = (select(func.max(HotItem.collected_at)).where(HotItem.source == Source.name)
              .correlate(Source).scalar_subquery())
    batch = (select(HotItem).where(HotItem.source == Source.name, HotItem.collected_at == latest)
             .order_by(HotItem.rank, HotItem.id).limit(50).correlate(Source).lateral())
    item = aliased(HotItem, batch)
    query = (select(Source, item).join_from(Source, batch, true())
             .where(Source.status != "disabled").order_by(Source.name, item.rank, item.id))
    if category:
        query = query.where(Source.category == category)

    grouped = {}
    for source, row in (await db.execute(query)).all():
        if source.name not in grouped:
            grouped[source.name] = GroupedHotResponse(
                source=source.name, display_name=source.display_name, category=source.category,
                last_collected_at=source.last_collected_at, items=[],
            )
        grouped[source.name].items.append(HotItemResponse.model_validate(row))
    return list(grouped.values())


@router.get("/{source}", response_model=PaginatedResponse)
async def get_hot_by_source(
    source: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    """Get hot items for a specific source with pagination."""
    # Count total
    count_query = select(func.count()).select_from(HotItem).where(HotItem.source == source)

    # Get the latest batch
    latest_query = select(func.max(HotItem.collected_at)).where(HotItem.source == source)
    latest_result = await db.execute(latest_query)
    latest_time = latest_result.scalar()

    if latest_time:
        count_query = count_query.where(HotItem.collected_at == latest_time)

    total_result = await db.execute(count_query)
    total = total_result.scalar() or 0

    # Fetch items
    offset = (page - 1) * page_size
    items_query = (
        select(HotItem)
        .where(HotItem.source == source)
        .order_by(HotItem.rank)
        .offset(offset)
        .limit(page_size)
    )
    if latest_time:
        items_query = items_query.where(HotItem.collected_at == latest_time)

    items_result = await db.execute(items_query)
    items = items_result.scalars().all()

    return PaginatedResponse(
        items=[HotItemResponse.model_validate(item) for item in items],
        total=total,
        page=page,
        page_size=page_size,
    )
