from sqlalchemy import (
    Column, String, Integer, BigInteger, Text, DateTime, Boolean,
    ForeignKey, JSON, Enum as SAEnum, Float
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
import uuid
import enum
from app.core.database import Base

def gen_uuid():
    return str(uuid.uuid4())

class Platform(str, enum.Enum):
    instagram = "instagram"
    youtube = "youtube"

class User(Base):
    __tablename__ = "users"

    id = Column(String, primary_key=True, default=gen_uuid)
    email = Column(String, unique=True, nullable=False, index=True)
    hashed_password = Column(String, nullable=False)
    display_name = Column(String, nullable=True)
    avatar_url = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    social_accounts = relationship("SocialAccount", back_populates="user", cascade="all, delete")
    posts = relationship("Post", back_populates="user", cascade="all, delete")
    settings = relationship("UserSettings", back_populates="user", uselist=False, cascade="all, delete")

class SocialAccount(Base):
    __tablename__ = "social_accounts"

    id = Column(String, primary_key=True, default=gen_uuid)
    user_id = Column(String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    platform = Column(SAEnum(Platform), nullable=False)
    platform_user_id = Column(String, nullable=False)
    access_token = Column(Text, nullable=False)
    refresh_token = Column(Text, nullable=True)
    token_expires_at = Column(DateTime(timezone=True), nullable=True)
    username = Column(String, nullable=True)
    connected_at = Column(DateTime(timezone=True), server_default=func.now())

    user = relationship("User", back_populates="social_accounts")

class Post(Base):
    __tablename__ = "posts"

    id = Column(String, primary_key=True, default=gen_uuid)
    user_id = Column(String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    platform = Column(SAEnum(Platform), nullable=False)
    platform_post_id = Column(String, nullable=False, index=True)
    caption = Column(Text, nullable=True)
    ai_caption = Column(Text, nullable=True)
    media_type = Column(String, nullable=True)       # IMAGE, VIDEO, CAROUSEL
    media_s3_url = Column(String, nullable=True)     # S3 URL for stored media
    media_thumbnail_url = Column(String, nullable=True)
    views = Column(BigInteger, default=0)
    likes = Column(BigInteger, default=0)
    comments = Column(BigInteger, default=0)
    shares = Column(BigInteger, default=0)
    posted_at = Column(DateTime(timezone=True), nullable=True)
    fetched_at = Column(DateTime(timezone=True), server_default=func.now())
    raw_metadata = Column(JSON, nullable=True)

    user = relationship("User", back_populates="posts")
    view_history = relationship("ViewHistory", back_populates="post", cascade="all, delete")

class ViewHistory(Base):
    __tablename__ = "view_history"

    id = Column(String, primary_key=True, default=gen_uuid)
    post_id = Column(String, ForeignKey("posts.id", ondelete="CASCADE"), nullable=False)
    recorded_at = Column(DateTime(timezone=True), server_default=func.now())
    views_snapshot = Column(BigInteger, default=0)
    likes_snapshot = Column(BigInteger, default=0)

    post = relationship("Post", back_populates="view_history")

class UserSettings(Base):
    __tablename__ = "user_settings"

    id = Column(String, primary_key=True, default=gen_uuid)
    user_id = Column(String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True)
    preferred_post_time = Column(String, default="09:00")  # HH:MM
    content_goals = Column(JSON, default=list)             # ["engagement", "reach"]
    auto_generate_captions = Column(Boolean, default=False)
    notify_on_milestone = Column(Boolean, default=True)
    theme = Column(String, default="dark")
    timezone = Column(String, default="UTC")

    user = relationship("User", back_populates="settings")