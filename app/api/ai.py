import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.models.hot_item import HotItem
from app.api.schemas import SummaryResponse
from app.services.ai.summarizer import summarize_single
from app.services.ai.keyword_extractor import extract_keywords
from app.services.content_service import article_content, summary_content_hash

router = APIRouter(prefix="/api/ai", tags=["ai"])
logger = logging.getLogger(__name__)


@router.post("/summary/{item_id}", response_model=SummaryResponse)
async def generate_summary(
    item_id: int,
    db: AsyncSession = Depends(get_db),
):
    """Generate an AI summary for a specific hot item on demand."""
    result = await db.execute(select(HotItem).where(HotItem.id == item_id))
    item = result.scalar_one_or_none()
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")

    title = item.title
    content, _ = article_content(title, item.raw_data)
    if not content:
        raise HTTPException(422, "暂无可用于生成摘要的正文或来源节选")
    if len(content) > 96000:
        raise HTTPException(422, "文章超过单次摘要支持的 96,000 字符")

    content_hash = summary_content_hash(title, content)
    if item.summary and item.summary_content_hash == content_hash:
        return SummaryResponse(id=item.id, summary=item.summary)

    await db.rollback()
    try:
        summary = await summarize_single(title, content)
    except Exception:
        logger.exception("Summary generation failed for item %d", item_id)
        raise HTTPException(502, "摘要生成失败，请稍后重试或检查模型连接")

    await db.execute(
        update(HotItem).where(HotItem.id == item_id)
        .values(summary=summary, summary_content_hash=content_hash)
    )
    await db.commit()
    return SummaryResponse(id=item_id, summary=summary)


@router.post("/keywords/{item_id}")
async def generate_keywords(
    item_id: int,
    db: AsyncSession = Depends(get_db),
):
    """Generate AI keywords for a specific hot item on demand."""
    result = await db.execute(select(HotItem).where(HotItem.id == item_id))
    item = result.scalar_one_or_none()
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")

    if item.keywords:
        return {"id": item.id, "keywords": item.keywords}

    keywords = await extract_keywords(item.title)
    item.keywords = keywords
    await db.commit()
    return {"id": item.id, "keywords": keywords}
