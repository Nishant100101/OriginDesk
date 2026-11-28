import logging
from fastapi import APIRouter, Depends, FastAPI, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from app.database import get_db
from app.models.tenant import Tenant
from app.schemas.tenant import TenantCreateRequest, TenantResponse

logger = logging.getLogger("Origin.routes.tenant")
router = APIRouter(
    prefix="/tenant",
    tags=["Tenant"]
)

# @app.get("/")

@router.post("/", response_model=TenantResponse, status_code=status.HTTP_201_CREATED)
async def create_tenant(
    req: TenantCreateRequest,
    db: AsyncSession = Depends(get_db),
) -> TenantResponse:
    tenant = Tenant(
        name=req.name.strip(),
        product_name=req.product_name.strip(),
        support_context=req.support_context.strip(),
    )
    db.add(tenant)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A tenant with this name already exists.",
        )
    await db.refresh(tenant)
    return TenantResponse(
        id=tenant.id,
        name=tenant.name,
        product_name=tenant.product_name,
        support_context=tenant.support_context,
    )