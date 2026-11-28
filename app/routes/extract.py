import asyncio
import logging
from fastapi import APIRouter, Depends, HTTPException,status
from pydantic import ValidationError
from google.genai.errors import APIError
from sqlalchemy import func, select
from app.database import get_db
from app.models.customer import Customer
from app.models.tenant import Tenant
from app.models.ticket import Ticket
from app.schemas.ticket import ExtractRequest
from app.services.extractor import extract_ticket
from app.utils.tenant import get_current_tenant
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger("Origin.routes.extract")
router = APIRouter(
    prefix="/extract",
    tags=["Extract"]
)

@router.post("/")
async def extract(
    req: ExtractRequest,
    tenant: Tenant = Depends(get_current_tenant),
    db: AsyncSession = Depends(get_db),
) -> dict:
    try:
        ticket, total_tokens, attempts = await extract_ticket(req.raw_email)
    except ValidationError as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Could not extract valid ticket after retries: {e.errors()}",
        )
    except TimeoutError:
        # logger.exception("Request timed out")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="LLM request timed out"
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

    customer_id = None
    if ticket.customer_email:
        customer_id = await db.scalar(
            select(Customer.id).where(
                Customer.tenant_id == tenant.id,
                func.lower(Customer.email) == ticket.customer_email.lower(),
            )
        )

    db_ticket = Ticket(
        tenant_id=tenant.id,
        customer_id=customer_id,
        category=ticket.category,
        priority=ticket.priority,
        order_or_invoice_id=ticket.order_or_invoice_id,
        amount_disputed=ticket.amount_disputed,
        issue_summary=ticket.issue_summary,
    )
    db.add(db_ticket)
    await db.commit()
    await db.refresh(db_ticket)

    return {
        "ticket_id": str(db_ticket.id),
        "customer_id": str(customer_id) if customer_id else None,
        "tenant_id": str(tenant.id),
        "ticket": ticket.model_dump(),
        "attempts": attempts,
        "total_tokens": total_tokens,
    }