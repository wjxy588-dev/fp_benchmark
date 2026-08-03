"""Demo Agent：内置的模拟 ReAct 智能体，用于离线演示与自测。

模拟思考 -> 工具调用 -> 观察 -> 回答的完整轨迹，
无需任何外部 API key 即可跑通平台全流程。
"""
import asyncio
import random
import re
from typing import Any

from .base import AgentResponse, BaseAgent

# 几个内置"工具"的可确定性回答规则
_RULES: list[tuple[str, str, str]] = [
    (r" capital of France", "search", "Paris"),
    (r"法国.*首都", "search", "巴黎"),
    (r"(\d+)\s*[*×]\s*(\d+)", "calculator", ""),  # 动态计算
    (r"1\+1", "calculator", "2"),
    (r" highest mountain", "search", "Mount Everest"),
    (r"最高.*山", "search", "珠穆朗玛峰"),
]


class DemoAgent(BaseAgent):
    async def _call(self, input_text: str, meta: dict[str, Any]) -> AgentResponse:
        # 模拟处理耗时
        await asyncio.sleep(random.uniform(0.05, 0.3))

        trajectory: list[dict[str, Any]] = []
        tool_calls = 0
        answer = ""
        tool, observation = None, ""

        for pattern, t, obs in _RULES:
            m = re.search(pattern, input_text)
            if m:
                tool = t
                if t == "calculator" and m.lastindex and m.lastindex >= 2:
                    observation = str(int(m.group(1)) * int(m.group(2)))
                else:
                    observation = obs
                break

        trajectory.append(
            {"type": "thought", "content": f"分析任务: {input_text[:80]}"}
        )
        if tool:
            tool_calls = 1
            trajectory.append(
                {
                    "type": "tool_call",
                    "tool": tool,
                    "args": {"query": input_text[:80]},
                }
            )
            await asyncio.sleep(random.uniform(0.02, 0.1))
            trajectory.append({"type": "observation", "content": observation})
            answer = observation
            trajectory.append(
                {"type": "thought", "content": f"根据{tool}的结果，答案是 {observation}"}
            )
        else:
            # 无匹配规则时的兜底回答（会有意答错一部分，便于演示通过率）
            if random.random() < 0.5:
                answer = "我不确定这个问题的答案。"
            else:
                answer = f"关于「{input_text[:40]}」，我需要更多信息才能准确回答。"
            trajectory.append({"type": "thought", "content": "无法确定，直接回答"})

        trajectory.append({"type": "final_answer", "content": answer})

        base = len(input_text) // 4
        return AgentResponse(
            output=answer,
            trajectory=trajectory,
            prompt_tokens=base + random.randint(20, 60),
            completion_tokens=len(answer) + random.randint(5, 30),
            tool_calls=tool_calls,
        )
