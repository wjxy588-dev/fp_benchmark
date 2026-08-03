"""Agent 适配器：把被评测的 Agent 统一抽象为 invoke(input, meta) -> AgentResponse。"""
import time
from dataclasses import dataclass, field
from typing import Any


@dataclass
class AgentResponse:
    output: str = ""
    trajectory: list[dict[str, Any]] = field(default_factory=list)
    prompt_tokens: int = 0
    completion_tokens: int = 0
    tool_calls: int = 0
    latency_ms: float = 0.0
    error: str = ""

    @property
    def steps(self) -> int:
        return len(self.trajectory)


class BaseAgent:
    """所有适配器的基类。子类实现 _call。"""

    def __init__(self, config: dict[str, Any]):
        self.config = config

    async def invoke(self, input_text: str, meta: dict[str, Any]) -> AgentResponse:
        t0 = time.perf_counter()
        resp = await self._call(input_text, meta or {})
        resp.latency_ms = round((time.perf_counter() - t0) * 1000, 1)
        return resp

    async def _call(self, input_text: str, meta: dict[str, Any]) -> AgentResponse:
        raise NotImplementedError
