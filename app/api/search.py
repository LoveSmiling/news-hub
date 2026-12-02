from datetime import datetime

from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy import select, func, desc, and_, or_
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.models.hot_item import HotItem
from app.api.schemas import PaginatedResponse, HotItemResponse

router = APIRouter(prefix="/api/search", tags=["search"])


@router.get("", response_model=PaginatedResponse)
async def search_hot_items(
    q: str = Query(..., min_length=1, max_length=200, description="搜索关键词"),
    source: str | None = Query(None, description="按来源过滤"),
    category: str | None = Query(None, description="按分类过滤"),
    start_date: datetime | None = Query(None, description="开始时间"),
    end_date: datetime | None = Query(None, description="结束时间"),
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    """Full-text search on hot item titles with optional filters."""
    terms = q.split()
    if not terms:
        raise HTTPException(422, "请输入搜索关键词")
    query = func.plainto_tsquery("simple", q)
    base = select(HotItem).where(or_(
        HotItem.title_tsv.op("@@")(query),
        and_(*(HotItem.title.icontains(term, autoescape=True) for term in terms)),
    ))

    # Apply filters
    if source:
        base = base.where(HotItem.source == source)
    if category:
        base = base.where(HotItem.category == category)
    if start_date:
        base = base.where(HotItem.collected_at >= start_date)
    if end_date:
        base = base.where(HotItem.collected_at <= end_date)

    # Get total count
    total_result = await db.execute(select(func.count()).select_from(base.subquery()))
    total = total_result.scalar() or 0

    # Get paginated results, ordered by relevance then time
    items_query = (
        base.order_by(
            desc(
                func.ts_rank(
                    HotItem.title_tsv,
                    query,
                )
            ),
            desc(HotItem.collected_at),
        )
        .offset((page - 1) * size)
        .limit(size)
    )

    result = await db.execute(items_query)
    items = result.scalars().all()

    return PaginatedResponse(
        items=[HotItemResponse.model_validate(item) for item in items],
        total=total,
        page=page,
        page_size=size,
    )
