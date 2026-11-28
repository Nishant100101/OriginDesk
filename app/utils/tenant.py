import uuid
from app.database import get_db
from app.models import Tenant
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import Depends, Header, HTTPException, status

async def get_current_tenant(
    x_tenant_id: uuid.UUID = Header(..., alias="X-Tenant-ID"),
    db: AsyncSession = Depends(get_db),
) -> Tenant:
    async with db.begin():
        tenant = await db.scalar(
            select(Tenant).where(Tenant.id == x_tenant_id)
        )

        if tenant is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Tenant not found.",
            )

    return tenant