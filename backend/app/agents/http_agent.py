"""HTTP Agent 适配器：评测任何暴露了 HTTP 接口的 Agent。

约定请求体（可用 config.request_template 覆盖）：
    {"input": "...", "meta": {...}}

约定响应 JSON 字段（均可通过 config.response_map 重映射）：
    output           最终回答文本
    trajectory       步骤数组 [{type, content, tool?, args?, observation?}]
    usage            {"prompt_tokens": n, "completion_tokens": n}
    tool_calls       工具调用次数（缺省时按 trajectory 中 tool_call 计数）
"""
from typing import Any

import httpx

from .base import AgentResponse, BaseAgent

DEFAULT_REQUEST = {"input": "{input}", "meta": "{meta}"}


def _render(template: Any, input_text: str, meta: dict) -> Any:
    if isinstance(template, str):
        return template.replace("{input}", input_text).replace(
            "{meta}", __import__("json").dumps(meta, ensure_ascii=False)
        )
    if isinstance(template, dict):
        return {k: _render(v, input_text, meta) for k, v in template.items()}
    if isinstance(template, list):
        return [_render(v, input_text, meta) for v in template]
    return template


class HttpAgent(BaseAgent):
    async def _call(self, input_text: str, meta: dict[str, Any]) -> AgentResponse:
        endpoint = self.config.get("endpoint", "")
        if not endpoint:
            return AgentResponse(error="http agent 缺少 endpoint 配置")
        headers = self.config.get("headers", {})
        timeout = float(self.config.get("timeout_s", 120))
        template = self.config.get("request_template", DEFAULT_REQUEST)
        rmap = self.config.get("response_map", {})
        payload = _render(template, input_text, meta)

        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                r = await client.post(endpoint, json=payload, headers=headers)
                r.raise_for_status()
                data = r.json()
        except Exception as e:  # noqa: BLE001
            return AgentResponse(error=f"调用 agent 失败: {e}")

        def pick(key: str, default=None):
            return data.get(rmap.get(key, key), default)

        trajectory = pick("trajectory", []) or []
        usage = pick("usage", {}) or {}
        tool_calls = pick("tool_calls")
        if tool_calls is None:
            tool_calls = sum(1 for s in trajectory if s.get("type") == "tool_call")

        return AgentResponse(
            output=str(pick("output", "") or ""),
            trajectory=trajectory,
            prompt_tokens=int(usage.get("prompt_tokens", 0) or 0),
            completion_tokens=int(usage.get("completion_tokens", 0) or 0),
            tool_calls=int(tool_calls or 0),
        )
