from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel, EmailStr
from app.core.database import get_db
from app.core.security import get_current_user
from app.services.auth_service import auth_service

router = APIRouter(prefix="/auth", tags=["Authentication"])

class RegisterRequest(BaseModel):
    email: EmailStr
    password: str
    display_name: str = ""

class LoginRequest(BaseModel):
    email: EmailStr
    password: str

@router.post("/register")
async def register(body: RegisterRequest, db: AsyncSession = Depends(get_db)):
    return await auth_service.register(db, body.email, body.password, body.display_name)

@router.post("/login")
async def login(body: LoginRequest, db: AsyncSession = Depends(get_db)):
    return await auth_service.login(db, body.email, body.password)

@router.get("/instagram/connect")
async def instagram_connect(current_user=Depends(get_current_user)):
    url = await auth_service.get_instagram_oauth_url()
    return {"oauth_url": url}

@router.get("/instagram/callback")
async def instagram_callback(
    code: str = Query(...),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user)
):
    return await auth_service.handle_instagram_callback(db, code, current_user["user_id"])

@router.get("/youtube/connect")
async def youtube_connect(current_user=Depends(get_current_user)):
    url = await auth_service.get_youtube_oauth_url()
    return {"oauth_url": url}

@router.get("/youtube/callback")
async def youtube_callback(
    code: str = Query(...),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user)
):
    return await auth_service.handle_youtube_callback(db, code, current_user["user_id"])