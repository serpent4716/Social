from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel
from typing import List
from app.core.database import get_db
from app.core.security import get_current_user
from app.services.ai_service import ai_agent_service
import json

router = APIRouter(prefix="/ai", tags=["AI Agent"])

class CaptionRequest(BaseModel):
    platform: str
    media_type: str = "post"
    existing_caption: str = ""
    goals: List[str] = ["engagement"]

class ChatMessage(BaseModel):
    role: str  # "user" | "assistant"
    content: str

class ChatRequest(BaseModel):
    message: str
    history: List[ChatMessage] = []

@router.get("/news")
async def get_news(
    keywords: str = "social media marketing",
    limit: int = 10,
    current_user=Depends(get_current_user)
):
    """Fetch curated social media news via Mediastack API."""
    return {"articles": await ai_agent_service.get_news(keywords, limit)}

@router.post("/caption")
async def generate_caption(
    body: CaptionRequest,
    current_user=Depends(get_current_user)
):
    """Generate an AI caption for a post using Google Gemini."""
    caption = await ai_agent_service.generate_caption(body.dict())
    return {"caption": caption}

@router.post("/chat/stream")
async def chat_stream(
    body: ChatRequest,
    current_user=Depends(get_current_user)
):
    """Stream chatbot responses using Server-Sent Events (SSE)."""
    history = [{"role": m.role, "content": m.content} for m in body.history]

    async def event_generator():
        async for chunk in ai_agent_service.stream_chat(body.message, history):
            yield f"data: {json.dumps({'text': chunk})}\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        }
    )