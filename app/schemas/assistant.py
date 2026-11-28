from typing import Any
from pydantic import BaseModel, Field

class AssistantRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)

class ToolCallTrace(BaseModel):
    step: int
    tool: str
    arguments: dict[str, Any]
    is_error: bool

class AssistantResponse(BaseModel):
    reply: str
    steps_used: int
    tool_calls: list[ToolCallTrace]
    total_tokens: int
    max_steps_reached: bool