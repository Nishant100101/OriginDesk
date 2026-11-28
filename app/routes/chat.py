import logging
from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from app.models.tenant import Tenant
from app.schemas import ChatRequest
from app.services.llm import stream_support_reply
from app.utils.tenant import get_current_tenant

logger = logging.getLogger("Origin.routes.chat")
router = APIRouter(
    prefix="/chat",
    tags=["Chat"]
)

@router.post("/")
async def chat(
    req: ChatRequest,
    tenant: Tenant = Depends(get_current_tenant),
) -> StreamingResponse:
    return StreamingResponse(
        stream_support_reply(
            user_message=req.message,
            product_name=tenant.product_name,
            support_context=tenant.support_context,
            tenant_id=tenant.id,
            temperature=req.temperature,
        ),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache"},
    )