import os
import json
import time
import asyncio
import logging
from typing import AsyncGenerator
from google import genai
from dotenv import load_dotenv
from google.genai import errors

load_dotenv()

client = genai.Client()
DEFAULT_MODEL = os.environ["DEFAULT_MODEL"]
logger = logging.getLogger("origin.llm")

SUPPORT_SYSTEM_PROMPT = """
You are a SaaS Support Desk agent for ORIGIN.
Only answer questions related to ORIGIN billing, software bugs, and account access.
Politely refuse off-topic questions such as cricket, recipes, and coding homework.
Keep every response under 3 sentences. Never claim to have verified transactions,
issued refunds, created tickets, or performed actions unless the application confirms them.
If verification is unavailable, explain that you cannot verify the transaction yet.
"""

def generate_support_reply(user_message: str, temperature: float = 0.0) -> dict:
    interaction = client.interactions.create(
        model=DEFAULT_MODEL,
        input=user_message,
        system_instruction=SUPPORT_SYSTEM_PROMPT,
        generation_config={"temperature": temperature},
        store=False,  
    )

    usage = interaction.usage

    return {
         "reply": interaction.output_text,
        "input_tokens": usage.total_input_tokens,
        "output_tokens": usage.total_output_tokens,
        "total_tokens": usage.total_tokens,
    }

async def stream_support_reply(
    user_message: str,
    temperature: float = 0.0,
) -> AsyncGenerator[str, None]:
    start_time = time.perf_counter()
    input_tokens = 0
    output_tokens = 0
    total_tokens = 0

    try:
        stream = await asyncio.wait_for(
            client.aio.interactions.create(
                model=DEFAULT_MODEL,
                input=user_message,
                system_instruction=SUPPORT_SYSTEM_PROMPT,
                generation_config={"temperature": temperature},
                store=False,
                stream=True,
            ),
            timeout=30.0,
        )

        async for event in stream:
            if event.event_type == "step.delta" and event.delta.type == "text":
                yield f"data: {json.dumps({'type': 'chunk', 'text': event.delta.text})}\n\n"
            elif event.event_type == "interaction.completed":
                usage = event.interaction.usage
                input_tokens = usage.total_input_tokens
                output_tokens = usage.total_output_tokens
                total_tokens = usage.total_tokens
            elif event.event_type == 'error':
                yield f"data: {json.dumps({'type': 'error', 'message': 'Upstream stream error'})}\n\n"
                return

        latency_ms = round(
            (time.perf_counter() - start_time) * 1000, 1
        )

        logger.info(
            "LLM stream completed | model=%s | input_tokens=%s | output_tokens=%s | total_tokens=%s | latency_ms=%s",
            DEFAULT_MODEL,
            input_tokens,
            output_tokens,
            total_tokens,
            latency_ms,
        )
        yield f"data: {json.dumps({'type': 'done', 'total_tokens': total_tokens})}\n\n"

    except asyncio.TimeoutError:
        logger.error("LLM request timed out")
        yield f"data: {json.dumps({'type': 'error', 'message': 'Request timed out. Please retry.'})}\n\n"

    except errors.APIError as e:
        status = getattr(e, "code", None)
        msg = (
            "Rate limit reached. Please wait a moment and try again."
            if status == 429
            else "Support AI is temporarily unavailable."
        )
        logger.error("Gemini APIError (status=%s): %s", status, e)
        yield f"data: {json.dumps({'type': 'error', 'message': msg})}\n\n"

    except Exception as e:
        logger.exception("Unexpected streaming error: %s", e)
        yield f"data: {json.dumps({'type': 'error', 'message': 'Internal streaming error.'})}\n\n"