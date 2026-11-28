import asyncio
import json
import logging
import time
import uuid
from google import genai
from dotenv import load_dotenv
from typing import AsyncGenerator
from google.genai import errors

load_dotenv()

logger = logging.getLogger("Origin.services.llm")

client = genai.Client()
DEFAULT_MODEL = "gemini-3.5-flash-lite"

def build_support_system_prompt(product_name: str, support_context: str) -> str:
    return (
        f"You are an official customer support assistant for {product_name}.\n"
        f"Company knowledge and policies:\n{support_context}\n\n"
        "Strict rules:\n"
        f"- Answer ONLY questions related to {product_name} using the policies above.\n"
        "- Politely refuse any off-topic question (sports, recipes, general coding, etc.).\n"
        "- Keep responses concise (under 4 sentences).\n"
        "- Never invent policies, account details, or claim you modified a database record."
    )

async def stream_support_reply(
    user_message: str,
    product_name: str,
    support_context: str,
    tenant_id: uuid.UUID,
    temperature: float = 0.0,
) -> AsyncGenerator[str, None]:
    start_time = time.perf_counter()
    input_tokens = 0
    output_tokens = 0
    total_tokens = 0
    system_prompt = build_support_system_prompt(product_name, support_context)

    try:
        stream = await asyncio.wait_for(
            client.aio.interactions.create(
                model=DEFAULT_MODEL,
                input=user_message,
                system_instruction=system_prompt,
                generation_config={"temperature": temperature},
                store=False,
                stream=True,
            ),
            timeout=30.0,
        )

        async for event in stream:
            if event.event_type == "step.delta" and event.delta.type == "text":
                payload = {"type": "chunk", "text": event.delta.text}
                yield f"data: {json.dumps(payload)}\n\n"

            elif event.event_type == "interaction.completed":
                usage = getattr(event.interaction, "usage", None)
                if usage:
                    input_tokens = usage.total_input_tokens or 0
                    output_tokens = usage.total_output_tokens or 0
                    total_tokens = usage.total_tokens or 0

            elif event.event_type == "error":
                payload = {"type": "error", "message": "Upstream stream error."}
                yield f"data: {json.dumps(payload)}\n\n"
                return

        latency_ms = round((time.perf_counter() - start_time) * 1000, 1)
        logger.info(
            "chat_complete tenant_id=%s model=%s input_tokens=%d output_tokens=%d total_tokens=%d latency_ms=%.1f",
            tenant_id,
            DEFAULT_MODEL,
            input_tokens,
            output_tokens,
            total_tokens,
            latency_ms,
        )
        yield f"data: {json.dumps({'type': 'done', 'total_tokens': total_tokens})}\n\n"

    except asyncio.TimeoutError:
        # logger.error("LLM stream timed out for tenant_id=%s", tenant_id)
        yield f"data: {json.dumps({'type': 'error', 'message': 'Request timed out. Please retry.'})}\n\n"

    except errors.APIError as e:
        code = getattr(e, "code", None)
        msg = (
            "Rate limit reached. Please wait a moment and retry."
            if code == 429
            else "Support AI is temporarily unavailable."
        )
        # logger.error("Gemini APIError (status=%s, tenant_id=%s): %s", code, tenant_id, e)
        yield f"data: {json.dumps({'type': 'error', 'message': msg})}\n\n"