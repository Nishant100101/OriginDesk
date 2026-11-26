import logging
from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from app.schemas import ChatRequest
from app.services.llm import stream_support_reply

logger = logging.getLogger("Origin.routes.chat")
router = APIRouter()

@router.post("/chat")
async def chat(req: ChatRequest):
    logger.info("Received chat request")
    return StreamingResponse(
        stream_support_reply(
            user_message=req.message,
            temperature=req.temperature
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
        }
    )