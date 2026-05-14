from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.models.models import UserSettings, User, Post, ViewHistory
from fastapi import HTTPException

class SettingsService:
    async def get_settings(self, db: AsyncSession, user_id: str):
        result = await db.execute(select(UserSettings).where(UserSettings.user_id == user_id))
        s = result.scalar_one_or_none()
        if not s:
            raise HTTPException(status_code=404, detail="Settings not found")
        return {
            "preferred_post_time": s.preferred_post_time,
            "content_goals": s.content_goals,
            "auto_generate_captions": s.auto_generate_captions,
            "notify_on_milestone": s.notify_on_milestone,
            "theme": s.theme,
            "timezone": s.timezone,
        }

    async def update_settings(self, db: AsyncSession, user_id: str, data: dict):
        result = await db.execute(select(UserSettings).where(UserSettings.user_id == user_id))
        s = result.scalar_one_or_none()
        if not s:
            raise HTTPException(status_code=404, detail="Settings not found")

        for key, value in data.items():
            if hasattr(s, key):
                setattr(s, key, value)

        return {"message": "Settings saved successfully"}

    async def get_analytics(self, db: AsyncSession, user_id: str, days: int = 30):
        from sqlalchemy import func, and_
        from datetime import datetime, timedelta

        since = datetime.utcnow() - timedelta(days=days)

        result = await db.execute(
            select(ViewHistory, Post.platform, Post.platform_post_id)
            .join(Post, ViewHistory.post_id == Post.id)
            .where(Post.user_id == user_id, ViewHistory.recorded_at >= since)
            .order_by(ViewHistory.recorded_at)
        )
        rows = result.all()

        timeline = {}
        for vh, platform, post_id in rows:
            date_key = str(vh.recorded_at.date())
            if date_key not in timeline:
                timeline[date_key] = {"date": date_key, "views": 0, "likes": 0}
            timeline[date_key]["views"] += vh.views_snapshot
            timeline[date_key]["likes"] += vh.likes_snapshot

        post_result = await db.execute(
            select(
                func.count(Post.id).label("total_posts"),
                func.sum(Post.views).label("total_views"),
                func.sum(Post.likes).label("total_likes"),
                func.sum(Post.comments).label("total_comments"),
            ).where(Post.user_id == user_id)
        )
        stats = post_result.one()

        return {
            "timeline": list(timeline.values()),
            "summary": {
                "total_posts": stats.total_posts or 0,
                "total_views": int(stats.total_views or 0),
                "total_likes": int(stats.total_likes or 0),
                "total_comments": int(stats.total_comments or 0),
            }
        }

settings_service = SettingsService()