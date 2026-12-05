
from typing import TypedDict

from langchain_core.messages import BaseMessage


class AgentState(TypedDict):

    requirement_id: str

    messages: list[BaseMessage]

    evidence: dict

    trace: list[dict]

    errors: list[str]

    rounds: int

    tool_calls: int

    usage: dict[str, int]

    stop_reason: str
