import httpx
import google.generativeai as genai
import json
import asyncio
from typing import AsyncIterator
from app.core.config import settings
from app.core.cache import cache_get, cache_set
from fastapi import HTTPException

genai.configure(api_key=settings.GEMINI_API_KEY)

class AIAgentService:
    async def get_news(self, keywords: str = "social media marketing", limit: int = 10) -> list:
        cache_key = f"news:{keywords}:{limit}"
        cached = await cache_get(cache_key)
        if cached:
            return json.loads(cached)

        async with httpx.AsyncClient() as client:
            resp = await client.get(
                "http://api.mediastack.com/v1/news",
                params={
                    "access_key": settings.MEDIASTACK_API_KEY,
                    "keywords": keywords,
                    "limit": limit,
                    "sort": "published_desc",
                    "languages": "en",
                }
            )
            if resp.status_code != 200:
                raise HTTPException(status_code=502, detail="Connection to Mediastack API failed—check your API key")
            data = resp.json().get("data", [])

        articles = [
            {
                "title": a.get("title"),
                "description": a.get("description"),
                "url": a.get("url"),
                "source": a.get("source"),
                "published_at": a.get("published_at"),
                "image": a.get("image"),
            }
            for a in data
        ]
        await cache_set(cache_key, json.dumps(articles), 3600)  # 1 hour cache
        return articles

    async def generate_caption(self, post_context: dict) -> str:
        platform = post_context.get("platform", "social media")
        media_type = post_context.get("media_type", "post")
        existing_caption = post_context.get("existing_caption", "")
        goals = post_context.get("goals", ["engagement"])

        prompt = f"""You are an expert social media copywriter.
Generate an engaging caption for a {platform} {media_type}.
Goals: {', '.join(goals)}
Existing caption for context: {existing_caption}

Rules:
- Be concise, punchy, and platform-appropriate
- Include 3-5 relevant hashtags
- Add a clear call-to-action
- Use emojis sparingly but effectively
- Return ONLY the caption, no explanation"""

        try:
            model = genai.GenerativeModel("gemini-pro")
            response = await asyncio.to_thread(model.generate_content, prompt)
            return response.text.strip()
        except Exception as e:
            raise HTTPException(status_code=502, detail=f"Gemini API error: {str(e)}")

    async def stream_chat(self, message: str, history: list) -> AsyncIterator[str]:
        """Stream chatbot responses using SSE."""
        system_context = """You are SocialHub Assistant, an expert social media management guide.
You help users:
1. Connect their Instagram and YouTube accounts
2. Understand their content analytics
3. Generate AI captions for posts
4. Set up posting schedules and content goals
5. Navigate the SocialHub dashboard

Always:
- Give pointwise, actionable replies
- Show immediate feedback messages like "Request sent, processing..."
- Be encouraging and specific
- Guide users step by step through any process
- If something fails, suggest exactly what to check"""

        conversation = [{"role": "user" if m["role"] == "user" else "model", "parts": [m["content"]]}
                       for m in history]
        conversation.append({"role": "user", "parts": [message]})

        try:
            model = genai.GenerativeModel("gemini-pro", system_instruction=system_context)

            def _generate():
                return model.generate_content(conversation, stream=True)

            response = await asyncio.to_thread(_generate)

            for chunk in response:
                if chunk.text:
                    yield chunk.text
        except Exception as e:
            yield f"\n\n⚠️ Assistant error: {str(e)}"

ai_agent_service = AIAgentService()