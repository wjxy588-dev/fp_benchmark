"""LLM-as-Judge 评分器：调用 OpenAI 兼容接口给 Agent 输出打分。

评分维度：正确性、完整性、指令遵循，输出 0~5 分与理由。
未配置 api_key 时降级为启发式离线评分（仅供演示）。
"""
import json
import os
import re
from typing import Any

import httpx

JUDGE_PROMPT = """你是一位严格的 AI 智能体评测专家。请根据任务、参考答案（若有）和评分标准，对被测智能体的回答进行评分。

【任务】
{input}

【参考答案】
{expected}

【评分标准】
{rubric}

【被测智能体的回答】
{output}

请从正确性、完整性、指令遵循三个维度综合打分（0-5 分，5 为完美）。
严格以 JSON 输出，不要输出任何其他内容：
{{"score": <0-5的数字>, "reason": "<一句话理由>"}}"""

DEFAULT_RUBRIC = "回答正确、完整、紧扣任务要求即可得高分；答非所问或包含明显错误应得低分。"


async def score_llm_judge(
    output: str,
    expected: str,
    input_text: str = "",
    judge_rubric: str = "",
    judge_config: dict | None = None,
    **_: Any,
) -> dict:
    cfg = dict(judge_config or {})
    api_key = cfg.get("api_key") or os.environ.get("JUDGE_API_KEY") or os.environ.get("OPENAI_API_KEY", "")
    base_url = (cfg.get("base_url") or os.environ.get("JUDGE_BASE_URL")
                or "https://api.openai.com/v1").rstrip("/")
    model = cfg.get("model") or os.environ.get("JUDGE_MODEL", "gpt-4o-mini")

    if not api_key:
        return _heuristic(output, expected, note="未配置 judge API key，使用离线启发式评分")

    prompt = JUDGE_PROMPT.format(
        input=input_text,
        expected=expected or "（无）",
        rubric=judge_rubric or DEFAULT_RUBRIC,
        output=output or "（空回答）",
    )
    try:
        async with httpx.AsyncClient(timeout=60) as client:
            r = await client.post(
                f"{base_url}/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json={
                    "model": model,
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0,
                },
            )
            r.raise_for_status()
            content = r.json()["choices"][0]["message"]["content"]
        m = re.search(r"\{.*\}", content, re.DOTALL)
        data = json.loads(m.group(0))
        score = max(0.0, min(5.0, float(data["score"])))
        return {"score": score / 5.0, "passed": score >= 3.0,
                "reason": data.get("reason", ""), "raw_score": score}
    except Exception as e:  # noqa: BLE001
        return {"score": 0.0, "passed": False, "reason": f"judge 调用失败: {e}"}


def _heuristic(output: str, expected: str, note: str = "") -> dict:
    """无 API key 时的离线降级：基于重合度的粗略估计。"""
    if not output.strip():
        return {"score": 0.0, "passed": False, "reason": f"{note}；空回答"}
    if expected:
        exp_tokens = set(re.findall(r"\w+", expected.lower()))
        out_tokens = set(re.findall(r"\w+", output.lower()))
        overlap = len(exp_tokens & out_tokens) / max(len(exp_tokens), 1)
        score = min(1.0, overlap * 1.5)
    else:
        score = 0.5
    return {"score": round(score, 3), "passed": score >= 0.6,
            "reason": f"{note}；重合度 {score:.2f}"}
