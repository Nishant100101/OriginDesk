import asyncio
import sys
import uuid
from sqlalchemy import select
from datetime import datetime, timedelta, timezone
from app.models import Customer, Note, Tenant, Ticket
from app.database import AsyncSessionLocal, Base, engine

ACME_TENANT_ID = uuid.UUID("11111111-1111-1111-1111-111111111111")
BETA_TENANT_ID = uuid.UUID("22222222-2222-2222-2222-222222222222")

async def seed(reset: bool = False) -> None:
    async with engine.begin() as conn:
        if reset:
            await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)

    now = datetime.now(timezone.utc)

    async with AsyncSessionLocal() as db:
        existing = await db.scalar(
            select(Tenant.id).where(Tenant.id == ACME_TENANT_ID)
        )
        if existing:
            print("Database already seeded. Skipping (use --reset to rebuild).")
            print(f"Acme Tenant ID: {ACME_TENANT_ID}")
            print(f"Beta Tenant ID: {BETA_TENANT_ID}")
            return
        
        acme = Tenant(
            id=ACME_TENANT_ID,
            name="Acme Corp",
            product_name="CloudDesk CRM",
            support_context=(
                "Plans: Free ($0, 1 user), Pro ($29/mo), Enterprise ($99/mo). "
                "Refund policy: 14-day refund window on monthly plans after billing verification. "
                "SLA: Pro responds in 24h; Enterprise responds in 4h. "
                "Support covers billing, software bugs, CSV exports, and account login."
            ),
        )
        beta = Tenant(
            id=BETA_TENANT_ID,
            name="Beta Corp",
            product_name="FinPulse Billing",
            support_context=(
                "Plans: Starter ($49/mo), Growth ($199/mo), Enterprise (custom). "
                "Refund policy: Strictly no refunds after 7 days; billing disputes require invoice ID. "
                "SLA: 2-hour response for payment outages and webhook failures. "
                "Support covers invoicing, webhooks, Stripe sync, and account permissions."
            ),
        )
        db.add_all([acme, beta])
        await db.flush()

        rahul = Customer(
            tenant_id=ACME_TENANT_ID,
            name="Rahul Sharma",
            email="rahul@acme.com",
            plan="pro",
        )
        priya = Customer(
            tenant_id=ACME_TENANT_ID,
            name="Priya Nair",
            email="priya@acme.com",
            plan="enterprise",
        )
        alex = Customer(
            tenant_id=ACME_TENANT_ID,
            name="Alex Chen",
            email="alex@acme.com",
            plan="free",
        )
        beta_secret = Customer(
            tenant_id=BETA_TENANT_ID,
            name="Beta Secret Client",
            email="secret@beta.com",
            plan="enterprise",
        )
        maya = Customer(
            tenant_id=BETA_TENANT_ID,
            name="Maya Lin",
            email="maya@beta.com",
            plan="pro",
        )
        db.add_all([rahul, priya, alex, beta_secret, maya])
        await db.flush()

        tickets = [
            Ticket(
                tenant_id=ACME_TENANT_ID,
                customer_id=rahul.id,
                category="billing",
                priority="urgent",
                order_or_invoice_id="INV-1001",
                amount_disputed=49.99,
                issue_summary="Duplicate monthly charge on Pro plan invoice.",
                status="open",
                created_at=now - timedelta(days=1),
            ),
            Ticket(
                tenant_id=ACME_TENANT_ID,
                customer_id=priya.id,
                category="bug",
                priority="high",
                issue_summary="CSV export crashes with 500 error on large tables.",
                status="open",
                created_at=now - timedelta(days=3),
            ),
            Ticket(
                tenant_id=ACME_TENANT_ID,
                customer_id=alex.id,
                category="feature_request",
                priority="low",
                issue_summary="Requested dark mode toggle in dashboard settings.",
                status="open",
                created_at=now - timedelta(days=18),
            ),
            Ticket(
                tenant_id=ACME_TENANT_ID,
                customer_id=rahul.id,
                category="account",
                priority="medium",
                issue_summary="Password reset link expired before use.",
                status="closed",
                created_at=now - timedelta(days=25),
            ),
            Ticket(
                tenant_id=BETA_TENANT_ID,
                customer_id=beta_secret.id,
                category="billing",
                priority="urgent",
                order_or_invoice_id="BETA-9901",
                amount_disputed=1200.00,
                issue_summary="Enterprise annual invoice overbilled by $1,200.",
                status="open",
                created_at=now - timedelta(days=2),
            ),
            Ticket(
                tenant_id=BETA_TENANT_ID,
                customer_id=maya.id,
                category="bug",
                priority="medium",
                issue_summary="Webhook retries stopped firing after timeout.",
                status="open",
                created_at=now - timedelta(days=20),
            ),
        ]
        db.add_all(tickets)

        notes = [
            Note(
                tenant_id=ACME_TENANT_ID,
                customer_id=rahul.id,
                text="VIP customer; always verify billing logs before issuing credits.",
            ),
            Note(
                tenant_id=BETA_TENANT_ID,
                customer_id=beta_secret.id,
                text="CONFIDENTIAL: Beta Corp renewal negotiation at $50k ARR.",
            ),
        ]
        db.add_all(notes)

        await db.commit()

    print("Seed completed successfully.")
    print(f"Acme (CloudDesk CRM):    {ACME_TENANT_ID}")
    print(f"Beta (FinPulse Billing): {BETA_TENANT_ID}")

async def main() -> None:
    reset = "--reset" in sys.argv
    try:
        await seed(reset=reset)
    finally:
        await engine.dispose()

if __name__ == "__main__":
    asyncio.run(main())