from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.core.security import get_current_user
from app.services.posts_service import posts_service

router = APIRouter(prefix="/posts", tags=["Posts"])

@router.get("/")
async def list_posts(
    platform: str = Query(None, description="Filter by 'instagram' or 'youtube'"),
    search: str = Query(None, description="Search by caption text"),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user)
):
    """List all posts with optional platform filter and caption search."""
    return await posts_service.get_posts(db, current_user["user_id"], platform, search, page, limit)

@router.get("/{post_id}")
async def get_post(
    post_id: str,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user)
):
    """Get detailed view of a single post including view history."""
    return await posts_service.get_post_detail(db, post_id, current_user["user_id"])

@router.post("/sync/instagram")
async def sync_instagram(
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user)
):
    """Sync posts from connected Instagram account."""
    return await posts_service.sync_instagram_posts(db, current_user["user_id"])

@router.post("/sync/youtube")
async def sync_youtube(
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user)
):
    """Sync videos from connected YouTube channel."""
    return await posts_service.sync_youtube_posts(db, current_user["user_id"])