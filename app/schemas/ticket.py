from pydantic import BaseModel, Field, field_validator
from enum import Enum

class Priority(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    URGENT = "urgent"

class Category(str, Enum):
    BILLING = "billing"
    BUG = "bug"
    ACCOUNT = "account"
    FEATURE_REQUEST = "feature_request"
    OTHER = "other"

class ExtractedTicket(BaseModel):
    customer_name: str | None = Field(
        default=None,
        description="The customer's full name, if explicitly mentioned in the ticket."
    )
    customer_email: str | None = Field(
        default=None,
        description="The customer's email address, if provided."
    )
    category: Category = Field(
        description="The main category that best describes the customer's issue."
    )
    priority: Priority = Field(
        description="The urgency level based on the impact and severity of the issue."
    )
    order_or_invoice_id: str | None = Field(
        default=None,
        description="The order ID or invoice ID mentioned by the customer, if available."
    )
    amount_disputed: float | None = Field(
        default=None,
        description="The monetary amount disputed by the customer, if explicitly mentioned."
    )
    issue_summary: str = Field(
        min_length=10,
        max_length=250,
        description="One concise sentence summarizing the core issue."
    )
    action_items: list[str] = Field(
        default_factory=list,
        description="Concrete next steps requested by the customer."
    )

    @field_validator("amount_disputed")
    @classmethod
    def amount_must_pst(cls, v: float | None) -> float | None:
        if v is not None and v <= 0:
            raise ValueError("amount_disputed must be greater than 0")
        return v

    @field_validator("customer_email")
    @classmethod
    def validate_email(cls, v: str | None) -> str | None:
        if v is None:
            return None

        v = v.strip()

        if v.lower() in ("n/a", "not provided", "unknown", ""):
            return None

        if "@" not in v or "." not in v:
            raise ValueError("Invalid customer email address")

        return v

class ExtractRequest(BaseModel):
    raw_email: str = Field(
        min_length=5,
        max_length=5000,
        description="Raw customer support email to extract ticket information from."
    )