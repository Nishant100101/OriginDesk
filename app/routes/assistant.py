import asyncio
from fastapi import APIRouter, Depends, HTTPException, status
from google.genai.errors import APIError
from app.utils.tenant import get_current_tenant
from app.models import Tenant
from app.schemas.assistant import AssistantRequest, AssistantResponse
from app.services.assistant import run_assistant

router = APIRouter(prefix="/assistant", tags=["Assistant"])

@router.post("", response_model=AssistantResponse)
async def ask_assistant(
    req: AssistantRequest,
    tenant: Tenant = Depends(get_current_tenant),
) -> AssistantResponse:
    try:
        result = await run_assistant(
            message=req.message,
            product_name=tenant.product_name,
            support_context=tenant.support_context,
            tenant_id=tenant.id,
        )
        return AssistantResponse(**result)
    except TimeoutError:
        # logger.exception("Request timed out")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Timed out"
        )
    except APIError as exc:
        # logger.exception("API error")
        if getattr(exc, "code", None) == 429:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded"
            )
        raise HTTPException(
            status_code=503,
            detail="Service unavailable"
        )