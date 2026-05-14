import json
import httpx
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from app.models.models import Post, SocialAccount, Platform, ViewHistory
from app.core.cache import cache_get, cache_set, cache_delete
from app.core.config import settings
from fastapi import HTTPException

CACHE_TTL = 900  # 15 minutes

class PostsService:
    async def get_posts(self, db: AsyncSession, user_id: str, platform: str = None,
                        search: str = None, page: int = 1, limit: int = 20):
        cache_key = f"posts:{user_id}:{platform}:{search}:{page}:{limit}"
        cached = await cache_get(cache_key)
        if cached:
            return json.loads(cached)

        query = select(Post).where(Post.user_id == user_id)
        if platform:
            query = query.where(Post.platform == platform)
        if search:
            query = query.where(Post.caption.ilike(f"%{search}%"))

        count_query = select(func.count()).select_from(query.subquery())
        total_result = await db.execute(count_query)
        total = total_result.scalar()

        query = query.order_by(Post.posted_at.desc()).offset((page - 1) * limit).limit(limit)
        result = await db.execute(query)
        posts = result.scalars().all()

        data = {
            "posts": [self._serialize_post(p) for p in posts],
            "total": total,
            "page": page,
            "limit": limit,
            "pages": (total + limit - 1) // limit,
        }
        await cache_set(cache_key, json.dumps(data, default=str), CACHE_TTL)
        return data

    async def get_post_detail(self, db: AsyncSession, post_id: str, user_id: str):
        cache_key = f"post_detail:{post_id}"
        cached = await cache_get(cache_key)
        if cached:
            return json.loads(cached)

        result = await db.execute(
            select(Post).where(Post.id == post_id, Post.user_id == user_id)
        )
        post = result.scalar_one_or_none()
        if not post:
            raise HTTPException(status_code=404, detail="Post not found")

        hist_result = await db.execute(
            select(ViewHistory).where(ViewHistory.post_id == post_id)
            .order_by(ViewHistory.recorded_at.desc()).limit(30)
        )
        history = hist_result.scalars().all()

        data = {
            **self._serialize_post(post),
            "view_history": [
                {"date": str(h.recorded_at), "views": h.views_snapshot, "likes": h.likes_snapshot}
                for h in reversed(history)
            ]
        }
        await cache_set(cache_key, json.dumps(data, default=str), 300)
        return data

    async def sync_instagram_posts(self, db: AsyncSession, user_id: str):
        result = await db.execute(
            select(SocialAccount).where(
                SocialAccount.user_id == user_id,
                SocialAccount.platform == Platform.instagram
            )
        )
        account = result.scalar_one_or_none()
        if not account:
            raise HTTPException(status_code=404, detail="Instagram account not connected. Please link your account first.")

        async with httpx.AsyncClient() as client:
            resp = await client.get(
                f"https://graph.instagram.com/me/media",
                params={
                    "fields": "id,caption,media_type,media_url,thumbnail_url,timestamp,like_count,comments_count",
                    "access_token": account.access_token,
                }
            )
            if resp.status_code != 200:
                raise HTTPException(status_code=502, detail="Connection to Instagram API failed—check your credentials")
            media_data = resp.json().get("data", [])

        synced = 0
        for item in media_data:
            existing = await db.execute(
                select(Post).where(Post.platform_post_id == item["id"], Post.user_id == user_id)
            )
            post = existing.scalar_one_or_none()
            if not post:
                post = Post(
                    user_id=user_id,
                    platform=Platform.instagram,
                    platform_post_id=item["id"],
                    caption=item.get("caption"),
                    media_type=item.get("media_type"),
                    media_s3_url=item.get("media_url"),
                    media_thumbnail_url=item.get("thumbnail_url"),
                    likes=item.get("like_count", 0),
                    comments=item.get("comments_count", 0),
                    raw_metadata=item,
                )
                db.add(post)
                synced += 1

        # Invalidate cache
        await cache_delete(f"posts:{user_id}:*")
        return {"message": f"Sync complete. {synced} new posts imported.", "synced": synced}

    async def sync_youtube_posts(self, db: AsyncSession, user_id: str):
        result = await db.execute(
            select(SocialAccount).where(
                SocialAccount.user_id == user_id,
                SocialAccount.platform == Platform.youtube
            )
        )
        account = result.scalar_one_or_none()
        if not account:
            raise HTTPException(status_code=404, detail="YouTube account not connected. Please link your account first.")

        async with httpx.AsyncClient() as client:
            resp = await client.get(
                "https://www.googleapis.com/youtube/v3/search",
                params={
                    "part": "snippet",
                    "forMine": True,
                    "type": "video",
                    "maxResults": 50,
                },
                headers={"Authorization": f"Bearer {account.access_token}"}
            )
            if resp.status_code != 200:
                raise HTTPException(status_code=502, detail="Connection to YouTube API failed—check your credentials")
            items = resp.json().get("items", [])

        synced = 0
        for item in items:
            video_id = item["id"]["videoId"]
            snippet = item["snippet"]
            existing = await db.execute(
                select(Post).where(Post.platform_post_id == video_id, Post.user_id == user_id)
            )
            if not existing.scalar_one_or_none():
                post = Post(
                    user_id=user_id,
                    platform=Platform.youtube,
                    platform_post_id=video_id,
                    caption=snippet.get("title"),
                    media_type="VIDEO",
                    media_thumbnail_url=snippet.get("thumbnails", {}).get("high", {}).get("url"),
                    raw_metadata=item,
                )
                db.add(post)
                synced += 1

        await cache_delete(f"posts:{user_id}:*")
        return {"message": f"Sync complete. {synced} new videos imported.", "synced": synced}

    def _serialize_post(self, post: Post) -> dict:
        return {
            "id": post.id,
            "platform": post.platform,
            "platform_post_id": post.platform_post_id,
            "caption": post.caption,
            "ai_caption": post.ai_caption,
            "media_type": post.media_type,
            "media_s3_url": post.media_s3_url,
            "media_thumbnail_url": post.media_thumbnail_url,
            "views": post.views,
            "likes": post.likes,
            "comments": post.comments,
            "shares": post.shares,
            "posted_at": str(post.posted_at) if post.posted_at else None,
            "fetched_at": str(post.fetched_at) if post.fetched_at else None,
        }

posts_service = PostsService()