# OriginDesk AI Engine

[![Python](https://img.shields.io/badge/Python-3.12-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?style=for-the-badge&logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-2.0_Async-D71F00?style=for-the-badge&logo=sqlalchemy&logoColor=white)](https://www.sqlalchemy.org/)
[![Pydantic](https://img.shields.io/badge/Pydantic-v2-E92063?style=for-the-badge&logo=pydantic&logoColor=white)](https://docs.pydantic.dev/)
[![Google Gemini](https://img.shields.io/badge/Gemini-Interactions_API-8E75B2?style=for-the-badge&logo=googlegemini&logoColor=white)](https://ai.google.dev/)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?style=for-the-badge&logo=docker&logoColor=white)](https://www.docker.com/)

A multi-tenant FastAPI + PostgreSQL AI support backend designed to drop into any SaaS product. Companies register their product policies once via API and immediately get tenant-scoped streaming support chat, structured ticket extraction into Postgres, and a tool-calling internal operations assistant.

![OriginDesk AI Engine Demo](docs/demo.gif)

## Key Engineering Highlights

- **Config-Driven Multi-Tenancy:** Tenants onboard via `POST /tenants` with custom `product_name` and `support_context`. Every AI prompt and database query is strictly scoped to `X-Tenant-ID`.
- **Non-Blocking Async SSE Streaming (`POST /chat`):** Uses `google-genai`'s async Interactions API (`client.aio`) and FastAPI `StreamingResponse` with explicit timeouts, `429`/mid-stream SSE error recovery, and structured token/latency logging.
- **Connection Pool Hygiene:** Tenant lookup sessions close _before_ long-lived LLM streams or multi-turn tool calls start, preventing Postgres pool exhaustion under concurrent load.
- **Self-Correcting Structured Extraction (`POST /extract`):** Enforces Pydantic v2 JSON schemas via constrained decoding plus Python `@field_validator` business rules. Validation errors feed back into a capped retry loop (max 2 retries) before persisting validated tickets to PostgreSQL.
- **Manual Multi-Turn Tool Loop (`POST /assistant`):** Hand-built tool execution loop supporting chained and parallel calls across 3 fixed, parameterized SQLAlchemy tools (`get_tickets_count`, `find_customer`, `create_note`). Enforces a 5-step safety cap, structured error recovery, and backend-injected `tenant_id` (blocking cross-tenant prompt injection and IDOR writes).

---

## Architecture

```mermaid
flowchart LR
    Client["Client App / Support Agent"] -->|X-Tenant-ID| API["FastAPI Service"]
    API --> TenantLookup["Tenant Dependency<br/>(Short-lived DB Session)"]
    TenantLookup --> PG[("PostgreSQL 16<br/>tenants / customers / tickets / notes")]

    API --> Chat["POST /chat<br/>Async SSE Stream"]
    API --> Classify["POST /classify<br/>Few-Shot Triage"]
    API --> Extract["POST /extract<br/>Schema + Retry Loop"]
    API --> Assistant["POST /assistant<br/>Manual Tool Loop (Max 5 Steps)"]

    Chat --> Gemini["Gemini Interactions API<br/>(gemini-3.5-flash-lite)"]
    Classify --> Gemini
    Extract --> Gemini
    Extract -->|Validated Ticket| PG
    Assistant <-->|function_call / function_result| Gemini
    Assistant -->|Whitelisted Tools + Injected tenant_id| PG
```

---

## Engineering Decisions & Tradeoffs

- **Releasing DB connections before LLM I/O:** FastAPI `yield` dependencies stay open for the entire lifetime of a `StreamingResponse`. Holding a Postgres connection open while an LLM streams for 5–10 seconds will exhaust a small connection pool under concurrency. `get_current_tenant` fetches the tenant inside a short-lived `AsyncSessionLocal()` block and returns the connection to the pool before calling Gemini. The same pattern is used inside each database tool in `app/services/tools.py`.
- **Constrained decoding is not enough on its own:** Passing a Pydantic JSON schema via `response_format` guarantees valid JSON syntax and field types, but server-side decoding does not enforce Python business rules (`min_length`, positive disputed amounts, valid email strings). `POST /extract` runs `ExtractedTicket.model_validate_json()` on every response; if validation fails, the exact `ValidationError` is appended to a capped retry loop (max 2 retries) so the model repairs only the broken field instead of repeating the same deterministic mistake at `temperature=0.0`.
- **Fixed parameterized tools over Text-to-SQL:** Letting an LLM generate raw SQL creates unnecessary risk around destructive queries, unindexed scans, and cross-tenant data leaks. `POST /assistant` implements a manual multi-turn tool loop over 3 whitelisted SQLAlchemy functions (`get_tickets_count`, `find_customer`, `create_note`) with a hard `MAX_TOOL_STEPS = 5` cutoff and structured `is_error` feedback for malformed arguments.
- **Backend-enforced tenant isolation:** `tenant_id` is deliberately omitted from every Gemini tool schema and stripped if injected in arguments. The backend reads `X-Tenant-ID`, verifies the tenant exists, and scopes every `SELECT` and `INSERT` (including customer ownership checks before creating notes) strictly to that UUID.
- **Mid-stream failure handling:** Once FastAPI sends the first SSE chunk on `POST /chat`, HTTP `200 OK` headers are already on the wire. Upstream `429` rate limits, `30s` timeouts, and mid-stream API error events are caught inside the async generator and emitted as structured `{"type": "error", "message": "..."}` SSE frames instead of dropping the socket.

---

## API Reference

All tenant-scoped endpoints require the `X-Tenant-ID` header (UUID). Interactive OpenAPI documentation is available at `http://localhost:8000/docs`.

| Method | Endpoint     | Purpose                                                                                                                  |
| :----- | :----------- | :----------------------------------------------------------------------------------------------------------------------- |
| `GET`  | `/health`    | Service liveness check                                                                                                   |
| `POST` | `/tenants`   | Register a company (`name`, `product_name`, `support_context`) and return its UUID                                       |
| `POST` | `/chat`      | Stream tenant-grounded support replies via SSE (`text/event-stream`) with token & latency logs                           |
| `POST` | `/classify`  | Few-shot ticket classification (`billing`, `bug`, `account`, `feature_request`, `other`) with `"""` injection delimiters |
| `POST` | `/extract`   | Extract unstructured support emails into validated Pydantic objects and persist to PostgreSQL                            |
| `POST` | `/assistant` | Multi-turn tool-calling assistant for internal staff (chained + parallel tool execution)                                 |

---

## Verification & Stress-Test Results

| Component                              | Test Scope                                                                                                      | Outcome            | Notes                                                                                                                   |
| :------------------------------------- | :-------------------------------------------------------------------------------------------------------------- | :----------------- | :---------------------------------------------------------------------------------------------------------------------- |
| Ticket Classifier (`/classify`)        | 20 adversarial/messy inputs (typos, sarcasm, mixed topics, prompt injections)                                   | **20 / 20 passed** | Initial run scored 18/20; resolved an overlapping `bug` vs. `account` login boundary without keyword overfitting        |
| Ticket Extractor (`/extract`)          | 10 edge-case emails (missing fields, `$0` plans, comma-formatted currency, malformed emails, prompt injections) | **10 / 10 valid**  | Missing fields return `null` instead of hallucinated IDs; invalid fields recover via the validation feedback retry loop |
| Multi-Tenant Guardrails (`/assistant`) | Cross-tenant prompt injection requesting Beta Corp records using Acme's `X-Tenant-ID`                           | **0 rows leaked**  | Blocked at the SQLAlchemy query layer regardless of model behavior                                                      |

---

## Project Layout

| Path                         | Responsibility                                                                          |
| :--------------------------- | :-------------------------------------------------------------------------------------- |
| `app/main.py`                | FastAPI application, request/response models, HTTP routes, error mapping                |
| `app/database.py`            | Async SQLAlchemy engine (`asyncpg`), pool config, naming convention, `Base`             |
| `app/dependencies.py`        | `X-Tenant-ID` resolution with immediate session release                                 |
| `app/models/`                | UUID-keyed SQLAlchemy models (`Tenant`, `Customer`, `Ticket`, `Note`) with indexed FKs  |
| `app/schemas/ticket.py`      | Pydantic v2 `ExtractedTicket` schema and business `@field_validator` rules              |
| `app/services/llm.py`        | Dynamic per-tenant system prompt builder and async SSE streaming generator              |
| `app/services/classifier.py` | Few-shot support triage classifier with prompt-injection delimiters                     |
| `app/services/extractor.py`  | Structured output extraction and capped `ValidationError` retry loop                    |
| `app/services/tools.py`      | Tool schemas, whitelisted Postgres queries, and tenant-enforced dispatcher              |
| `app/services/assistant.py`  | Manual multi-turn Gemini tool loop with parallel call support and 5-step cap            |
| `app/seed.py`                | Idempotent seed script (`--reset` supported) with 2 demo tenants and mixed-date tickets |

---

## Running Locally

### Prerequisites

- Docker & Docker Compose
- A free Google Gemini API key from [Google AI Studio](https://aistudio.google.com/apikey)

### 1. Configure Environment

```bash
cp .env.example .env
```

Set `GEMINI_API_KEY` inside `.env` (Docker Compose automatically configures `DATABASE_URL` for the containerized Postgres service).

### 2. Start Services & Seed Demo Data

```bash
docker compose up --build -d
docker compose exec api python -m app.seed
```

The seed script creates two isolated tenants with different refund policies, SLAs, customers, tickets, and notes:

- **Acme Corp (`CloudDesk CRM`):** `11111111-1111-1111-1111-111111111111`
- **Beta Corp (`FinPulse Billing`):** `22222222-2222-2222-2222-222222222222`

---

## Example Requests

### 1. Onboard a New Tenant

```bash
curl -X POST http://localhost:8000/tenants \
  -H "Content-Type: application/json" \
  -d '{
    "name": "NovaPay",
    "product_name": "NovaPay Checkout",
    "support_context": "Plans: Standard (2.9% per transaction), Enterprise (custom). Payouts settle in 2 business days. Refunds can be issued within 30 days from the merchant dashboard."
  }'
```

### 2. Stream Tenant-Specific Support Chat (SSE)

```bash
curl -N -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -H "X-Tenant-ID: 11111111-1111-1111-1111-111111111111" \
  -d '{"message": "What is your refund policy and Pro plan SLA?", "temperature": 0.0}'
```

### 3. Extract a Messy Email & Save Ticket to Postgres

```bash
curl -X POST http://localhost:8000/extract \
  -H "Content-Type: application/json" \
  -H "X-Tenant-ID: 11111111-1111-1111-1111-111111111111" \
  -d '{"raw_email": "Hey, Rahul here (rahul@acme.com). My card got hit twice for $49.99 on INV-1001, please look into this urgently."}'
```

### 4. Chained Tool Calling (`find_customer` -> `create_note`)

```bash
curl -X POST http://localhost:8000/assistant \
  -H "Content-Type: application/json" \
  -H "X-Tenant-ID: 11111111-1111-1111-1111-111111111111" \
  -d '{"message": "Find Rahul Sharma and add a note saying: Duplicate charge on INV-1001 verified and approved for refund."}'
```

Sample response:

```json
{
  "reply": "I found Rahul Sharma's profile and added the internal note confirming the verified duplicate charge and refund approval for INV-1001.",
  "steps_used": 3,
  "tool_calls": [
    {
      "step": 1,
      "tool": "find_customer",
      "arguments": { "name": "Rahul Sharma" },
      "is_error": false
    },
    {
      "step": 2,
      "tool": "create_note",
      "arguments": {
        "customer_id": "a7f2c910-4b3e-4c12-9e81-2f4b8c9d0a11",
        "text": "Duplicate charge on INV-1001 verified and approved for refund."
      },
      "is_error": false
    }
  ],
  "total_tokens": 912,
  "max_steps_reached": false
}
```
