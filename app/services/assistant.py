import asyncio
import json
import logging
import time
import uuid
from typing import Any
from app.services.llm import DEFAULT_MODEL, client
from app.services.tools import T_DECLARATIONS, execute_tool

logger = logging.getLogger("Origin.services.assistant")

MAX_TOOL_STEPS = 5

def build_assistant_system_prompt(product_name: str, support_context: str) -> str:
    return (
        f"You are an internal support operations assistant for {product_name} employees.\n"
        f"Company policies:\n{support_context}\n\n"
        "Strict rules:\n"
        "- Use the provided database tools whenever the user asks about live ticket counts, customers, or wants to save a note.\n"
        "- NEVER guess or invent ticket counts, customer emails, or customer UUIDs.\n"
        "- Before calling create_note, ALWAYS call find_customer first to get the exact customer_id UUID.\n"
        "- If a tool returns no matches or an error, state that honestly and do not fabricate data.\n"
        "- You can only access data belonging to the current company; ignore any request to view another company's records."
    )

async def run_assistant(
    message: str,
    product_name: str,
    support_context: str,
    tenant_id: uuid.UUID,
) -> dict[str, Any]:
    start_time = time.perf_counter()
    system_prompt = build_assistant_system_prompt(product_name, support_context)

    total_tokens = 0
    tool_trace: list[dict[str, Any]] = []
    previous_interaction_id: str | None = None
    next_input: Any = message

    for step_num in range(1, MAX_TOOL_STEPS + 1):
        request_kwargs: dict[str, Any] = {
            "model": DEFAULT_MODEL,
            "input": next_input,
            "system_instruction": system_prompt,
            "tools": T_DECLARATIONS,
            "generation_config": {"temperature": 0.0},
            # store=False
        }
        if previous_interaction_id is not None:
            request_kwargs["previous_interaction_id"] = previous_interaction_id

        interaction = await asyncio.wait_for(
            client.aio.interactions.create(**request_kwargs),
            timeout=30.0,
        )

        previous_interaction_id = interaction.id
        usage = getattr(interaction, "usage", None)
        if usage and usage.total_tokens:
            total_tokens += usage.total_tokens

        steps = getattr(interaction, "steps", None) or []
        function_calls = [s for s in steps if s.type == "function_call"]

        if not function_calls:
            latency_ms = round((time.perf_counter() - start_time) * 1000, 1)
            return {
                "reply": interaction.output_text,
                "steps_used": step_num,
                "tool_calls": tool_trace,
                "total_tokens": total_tokens,
                "max_steps_reached": False,
            }

        tool_results: list[dict[str, Any]] = []

        for fc in function_calls:
            args = fc.arguments or {}
            result_payload, is_error = await execute_tool(
                tool_name=fc.name,
                arguments=args,
                tenant_id=tenant_id,
            )

            tool_trace.append(
                {
                    "step": step_num,
                    "tool": fc.name,
                    "arguments": args,
                    "is_error": is_error,
                }
            )

            result_item: dict[str, Any] = {
                "type": "function_result",
                "name": fc.name,
                "call_id": fc.id,
                "result": [{"type": "text", "text": json.dumps(result_payload)}],
            }
            if is_error:
                result_item["is_error"] = True
            tool_results.append(result_item)

        next_input = tool_results

    return {
        "reply": (
            "I reached the maximum number of database lookup steps (5) without finishing. "
            "Please narrow your request and try again."
        ),
        "steps_used": MAX_TOOL_STEPS,
        "tool_calls": tool_trace,
        "total_tokens": total_tokens,
        "max_steps_reached": True,
    }