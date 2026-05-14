import httpx
from datetime import datetime
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.models.models import User, SocialAccount, Platform, UserSettings
from app.core.security import hash_password, verify_password, create_access_token
from app.core.config import settings
from fastapi import HTTPException, status

class AuthService:
    async def register(self, db: AsyncSession, email: str, password: str, display_name: str):
        result = await db.execute(select(User).where(User.email == email))
        if result.scalar_one_or_none():
            raise HTTPException(status_code=400, detail="Email already registered")

        user = User(email=email, hashed_password=hash_password(password), display_name=display_name)
        db.add(user)
        await db.flush()

        user_settings = UserSettings(user_id=user.id)
        db.add(user_settings)

        token = create_access_token({"sub": user.id})
        return {"access_token": token, "token_type": "bearer", "user_id": user.id}

    async def login(self, db: AsyncSession, email: str, password: str):
        result = await db.execute(select(User).where(User.email == email))
        user = result.scalar_one_or_none()
        if not user or not verify_password(password, user.hashed_password):
            raise HTTPException(status_code=401, detail="Invalid email or password")

        token = create_access_token({"sub": user.id})
        return {"access_token": token, "token_type": "bearer", "user_id": user.id}

    async def get_instagram_oauth_url(self) -> str:
        params = (
            f"client_id={settings.INSTAGRAM_CLIENT_ID}"
            f"&redirect_uri={settings.INSTAGRAM_REDIRECT_URI}"
            f"&scope=user_profile,user_media"
            f"&response_type=code"
        )
        return f"https://api.instagram.com/oauth/authorize?{params}"

    async def handle_instagram_callback(self, db: AsyncSession, code: str, user_id: str):
        async with httpx.AsyncClient() as client:
            # Exchange code for token
            resp = await client.post("https://api.instagram.com/oauth/access_token", data={
                "client_id": settings.INSTAGRAM_CLIENT_ID,
                "client_secret": settings.INSTAGRAM_CLIENT_SECRET,
                "grant_type": "authorization_code",
                "redirect_uri": settings.INSTAGRAM_REDIRECT_URI,
                "code": code,
            })
            if resp.status_code != 200:
                raise HTTPException(status_code=400, detail="Instagram token exchange failed—check your credentials")
            token_data = resp.json()

            # Get long-lived token
            ll_resp = await client.get(
                "https://graph.instagram.com/access_token",
                params={
                    "grant_type": "ig_exchange_token",
                    "client_secret": settings.INSTAGRAM_CLIENT_SECRET,
                    "access_token": token_data["access_token"],
                }
            )
            ll_data = ll_resp.json()

            # Fetch profile
            profile_resp = await client.get(
                f"https://graph.instagram.com/me",
                params={"fields": "id,username", "access_token": ll_data.get("access_token", token_data["access_token"])}
            )
            profile = profile_resp.json()

        # Upsert social account
        result = await db.execute(
            select(SocialAccount).where(
                SocialAccount.user_id == user_id,
                SocialAccount.platform == Platform.instagram
            )
        )
        acct = result.scalar_one_or_none()
        if acct:
            acct.access_token = ll_data.get("access_token", token_data["access_token"])
            acct.platform_user_id = profile.get("id", "")
            acct.username = profile.get("username", "")
        else:
            acct = SocialAccount(
                user_id=user_id,
                platform=Platform.instagram,
                platform_user_id=profile.get("id", ""),
                access_token=ll_data.get("access_token", token_data["access_token"]),
                username=profile.get("username", ""),
            )
            db.add(acct)

        return {"message": f"Instagram account @{profile.get('username')} connected successfully"}

    async def get_youtube_oauth_url(self) -> str:
        params = (
            f"client_id={settings.YOUTUBE_CLIENT_ID}"
            f"&redirect_uri={settings.YOUTUBE_REDIRECT_URI}"
            f"&response_type=code"
            f"&scope=https://www.googleapis.com/auth/youtube.readonly"
            f"&access_type=offline"
        )
        return f"https://accounts.google.com/o/oauth2/v2/auth?{params}"

    async def handle_youtube_callback(self, db: AsyncSession, code: str, user_id: str):
        async with httpx.AsyncClient() as client:
            resp = await client.post("https://oauth2.googleapis.com/token", data={
                "client_id": settings.YOUTUBE_CLIENT_ID,
                "client_secret": settings.YOUTUBE_CLIENT_SECRET,
                "redirect_uri": settings.YOUTUBE_REDIRECT_URI,
                "grant_type": "authorization_code",
                "code": code,
            })
            if resp.status_code != 200:
                raise HTTPException(status_code=400, detail="YouTube token exchange failed—check your credentials")
            token_data = resp.json()

            channel_resp = await client.get(
                "https://www.googleapis.com/youtube/v3/channels",
                params={"part": "snippet", "mine": True},
                headers={"Authorization": f"Bearer {token_data['access_token']}"}
            )
            channel_data = channel_resp.json()
            channel = channel_data.get("items", [{}])[0]
            channel_id = channel.get("id", "")
            channel_title = channel.get("snippet", {}).get("title", "")

        result = await db.execute(
            select(SocialAccount).where(
                SocialAccount.user_id == user_id,
                SocialAccount.platform == Platform.youtube
            )
        )
        acct = result.scalar_one_or_none()
        if acct:
            acct.access_token = token_data["access_token"]
            acct.refresh_token = token_data.get("refresh_token")
            acct.platform_user_id = channel_id
            acct.username = channel_title
        else:
            acct = SocialAccount(
                user_id=user_id,
                platform=Platform.youtube,
                platform_user_id=channel_id,
                access_token=token_data["access_token"],
                refresh_token=token_data.get("refresh_token"),
                username=channel_title,
            )
            db.add(acct)

        return {"message": f"YouTube channel '{channel_title}' connected successfully"}

auth_service = AuthService()