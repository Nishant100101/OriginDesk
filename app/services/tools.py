import uuid
from typing import Any
from datetime import datetime, timedelta, timezone
from sqlalchemy import func, or_, select
from app.database import AsyncSessionLocal
from app.models import Customer, Note, Ticket

T_DECLARATIONS: list[dict[str, Any]] = [
    {
        "type": "function",
        "name": "get_tickets_count",
        "description": (
            "Count support tickets created in the last N days for the current company. "
            "Also returns a breakdown by status and priority."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "days": {
                    "type": "integer",
                    "description": "Number of past days to look back (between 1 and 365). Use 7 for 'this week'.",
                },
                "status": {
                    "type": "string",
                    "enum": ["open", "closed"],
                    "description": "Optional filter for ticket status ('open' or 'closed'). Omit to count all.",
                },
            },
            "required": ["days"],
        },
    },
    {
        "type": "function",
        "name": "find_customer",
        "description": (
            "Search customers by name or email (case-insensitive partial match) for the current company. "
            "Returns matching customer IDs, emails, plans, ticket counts, and recent notes."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "name": {
                    "type": "string",
                    "description": "Customer name or email fragment to search for (e.g., 'Rahul' or 'rahul@acme.com').",
                }
            },
            "required": ["name"],
        },
    },
    {
        "type": "function",
        "name": "create_note",
        "description": (
            "Add a new internal support note to an existing customer's profile. "
            "You MUST call find_customer first to obtain a valid customer_id UUID."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "customer_id": {
                    "type": "string",
                    "description": "The exact UUID of the customer returned by find_customer.",
                },
                "text": {
                    "type": "string",
                    "description": "The internal note content to save (1 to 1000 characters).",
                },
            },
            "required": ["customer_id", "text"],
        },
    },
]

async def get_tickets_count(
    tenant_id: uuid.UUID,
    days: int,
    status: str | None = None,
) -> dict[str, Any]:
    if not isinstance(days, int) or days < 1 or days > 365:
        raise ValueError("days must be an integer between 1 and 365.")
    if status is not None and status not in {"open", "closed"}:
        raise ValueError("status must be 'open' or 'closed'.")

    cutoff = datetime.now(timezone.utc) - timedelta(days=days)

    async with AsyncSessionLocal() as db:
        filters = [
            Ticket.tenant_id == tenant_id,
            Ticket.created_at >= cutoff,
        ]
        if status is not None:
            filters.append(Ticket.status == status)

        rows = (
            await db.execute(
                select(Ticket.priority, Ticket.status, func.count(Ticket.id))
                .where(*filters)
                .group_by(Ticket.priority, Ticket.status)
            )
        ).all()

    total = sum(count for _, _, count in rows)
    by_priority: dict[str, int] = {}
    by_status: dict[str, int] = {}
    for priority, row_status, count in rows:
        by_priority[priority] = by_priority.get(priority, 0) + count
        by_status[row_status] = by_status.get(row_status, 0) + count

    return {
        "days": days,
        "status_filter": status,
        "total_tickets": total,
        "by_priority": by_priority,
        "by_status": by_status,
    }

async def find_customer(
    tenant_id: uuid.UUID,
    name: str,
) -> dict[str, Any]:
    query = name.strip()
    if not query:
        raise ValueError("Search query 'name' cannot be empty.")

    pattern = f"%{query}%"

    async with AsyncSessionLocal() as db:
        customers = (
            await db.scalars(
                select(Customer)
                .where(
                    Customer.tenant_id == tenant_id,
                    or_(
                        Customer.name.ilike(pattern),
                        Customer.email.ilike(pattern),
                    ),
                )
                .limit(10)
            )
        ).all()

        results = []
        for c in customers:
            open_tickets = await db.scalar(
                select(func.count(Ticket.id)).where(
                    Ticket.tenant_id == tenant_id,
                    Ticket.customer_id == c.id,
                    Ticket.status == "open",
                )
            )
            recent_notes = (
                await db.scalars(
                    select(Note.text)
                    .where(
                        Note.tenant_id == tenant_id,
                        Note.customer_id == c.id,
                    )
                    .order_by(Note.created_at.desc())
                    .limit(3)
                )
            ).all()

            results.append(
                {
                    "customer_id": str(c.id),
                    "name": c.name,
                    "email": c.email,
                    "plan": c.plan,
                    "open_tickets_count": open_tickets or 0,
                    "recent_notes": list(recent_notes),
                }
            )

    return {
        "query": query,
        "matches_found": len(results),
        "customers": results,
    }

async def create_note(
    tenant_id: uuid.UUID,
    customer_id: str,
    text: str,
) -> dict[str, Any]:
    note_text = text.strip()
    if not note_text or len(note_text) > 1000:
        raise ValueError("Note text must be between 1 and 1000 characters.")

    try:
        cust_uuid = uuid.UUID(customer_id)
    except (ValueError, TypeError):
        raise ValueError(
            "Invalid customer_id UUID format. Call find_customer first to get the exact UUID."
        )

    async with AsyncSessionLocal() as db:
        customer = await db.scalar(
            select(Customer).where(
                Customer.id == cust_uuid,
                Customer.tenant_id == tenant_id,
            )
        )
        if customer is None:
            raise ValueError(
                "Customer not found in your organization. Cannot create note."
            )

        note = Note(
            tenant_id=tenant_id,
            customer_id=customer.id,
            text=note_text,
        )
        db.add(note)
        await db.commit()
        await db.refresh(note)

    return {
        "note_id": str(note.id),
        "customer_id": str(customer.id),
        "customer_name": customer.name,
        "text": note.text,
        "created_at": note.created_at.isoformat(),
    }

T_REGISTRY = {
    "get_tickets_count": get_tickets_count,
    "find_customer": find_customer,
    "create_note": create_note,
}

async def execute_tool(
    tool_name: str,
    arguments: dict[str, Any] | None,
    tenant_id: uuid.UUID,
) -> tuple[dict[str, Any], bool]:
    fn = T_REGISTRY.get(tool_name)
    if fn is None:
        return {"error": f"Unknown tool '{tool_name}'."}, True

    safe_args = dict(arguments or {})
    safe_args.pop("tenant_id", None)

    try:
        result = await fn(tenant_id=tenant_id, **safe_args)
        return result, False
    except (ValueError, TypeError) as e:
        return {"error": str(e)}, True
    except Exception:
        return {"error": "Internal database error while executing tool."}, True