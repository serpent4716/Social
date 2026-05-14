from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel
from typing import List, Optional
from app.core.database import get_db
from app.core.security import get_current_user
from app.services.settings_service import settings_service

router = APIRouter(prefix="/settings", tags=["Settings & Analytics"])

class SettingsUpdate(BaseModel):
    preferred_post_time: Optional[str] = None
    content_goals: Optional[List[str]] = None
    auto_generate_captions: Optional[bool] = None
    notify_on_milestone: Optional[bool] = None
    theme: Optional[str] = None
    timezone: Optional[str] = None

@router.get("/")
async def get_settings(
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user)
):
    return await settings_service.get_settings(db, current_user["user_id"])

@router.patch("/")
async def update_settings(
    body: SettingsUpdate,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user)
):
    return await settings_service.update_settings(db, current_user["user_id"], body.dict(exclude_none=True))

@router.get("/analytics")
async def get_analytics(
    days: int = Query(30, ge=7, le=365),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user)
):
    return await settings_service.get_analytics(db, current_user["user_id"], days)