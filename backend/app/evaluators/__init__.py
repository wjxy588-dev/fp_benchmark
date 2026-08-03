import asyncio
import inspect

from .llm_judge import score_llm_judge
from .rule_based import RULE_EVALUATORS

ALL_EVALUATORS = sorted([*RULE_EVALUATORS.keys(), "llm_judge"])


async def run_evaluators(
    names: list[str],
    *,
    output: str,
    expected: str,
    input_text: str = "",
    judge_rubric: str = "",
    judge_config: dict | None = None,
) -> dict:
    """运行指定评分器集合，返回 {name: {score, passed, reason}} 及综合分。"""
    scores: dict[str, dict] = {}
    for name in names:
        if name == "llm_judge":
            fn = score_llm_judge
        elif name in RULE_EVALUATORS:
            fn = RULE_EVALUATORS[name]
        else:
            scores[name] = {"score": 0.0, "passed": False, "reason": f"未知评分器: {name}"}
            continue
        kwargs = dict(output=output, expected=expected, input_text=input_text,
                      judge_rubric=judge_rubric, judge_config=judge_config)
        try:
            if inspect.iscoroutinefunction(fn):
                scores[name] = await fn(**kwargs)
            else:
                scores[name] = await asyncio.to_thread(fn, **kwargs)
        except Exception as e:  # noqa: BLE001
            scores[name] = {"score": 0.0, "passed": False, "reason": f"评分异常: {e}"}

    valid = [s["score"] for s in scores.values() if isinstance(s.get("score"), (int, float))]
    aggregate = round(sum(valid) / len(valid), 4) if valid else None
    return {"scores": scores, "aggregate": aggregate}
