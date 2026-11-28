import uuid
from pydantic import BaseModel, Field

class TenantCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    product_name: str = Field(..., min_length=2, max_length=120)
    support_context: str = Field(..., min_length=20, max_length=4000)

class TenantResponse(BaseModel):
    id: uuid.UUID
    name: str
    product_name: str
    support_context: str