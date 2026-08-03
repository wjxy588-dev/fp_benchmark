"""确定性规则评分器：exact / contains / regex / numeric。"""
import json
import re
from typing import Any


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").strip().lower())


def score_exact(output: str, expected: str, **_: Any) -> dict:
    """归一化后完全匹配。"""
    passed = _norm(output) == _norm(expected)
    return {"score": 1.0 if passed else 0.0, "passed": passed,
            "reason": "输出与参考答案完全一致" if passed else "输出与参考答案不一致"}


def score_contains(output: str, expected: str, **_: Any) -> dict:
    """输出包含参考答案（归一化后）。expected 可用 | 分隔多个候选，任一命中即通过。"""
    if not expected:
        return {"score": 0.0, "passed": False, "reason": "缺少参考答案"}
    cands = [_norm(c) for c in expected.split("|") if c.strip()]
    out = _norm(output)
    hit = [c for c in cands if c in out]
    passed = bool(hit)
    return {"score": 1.0 if passed else 0.0, "passed": passed,
            "reason": f"命中答案: {hit[0]}" if passed else "输出未包含任何参考答案"}


def score_regex(output: str, expected: str, **_: Any) -> dict:
    """expected 作为正则表达式匹配输出。"""
    try:
        passed = bool(re.search(expected, output or "", re.DOTALL))
    except re.error as e:
        return {"score": 0.0, "passed": False, "reason": f"正则无效: {e}"}
    return {"score": 1.0 if passed else 0.0, "passed": passed,
            "reason": "正则匹配成功" if passed else f"正则不匹配: {expected}"}


def _extract_number(s: str) -> float | None:
    m = re.search(r"-?\d+(?:\.\d+)?", s.replace(",", ""))
    return float(m.group(0)) if m else None


def score_numeric(output: str, expected: str, **_: Any) -> dict:
    """抽取输出中的首个数字与参考答案数字比较（容差 1e-6）。"""
    o, e = _extract_number(output or ""), _extract_number(expected or "")
    if o is None or e is None:
        return {"score": 0.0, "passed": False,
                "reason": "无法从输出或参考答案中提取数字"}
    passed = abs(o - e) < 1e-6
    return {"score": 1.0 if passed else 0.0, "passed": passed,
            "reason": f"数值匹配 ({o})" if passed else f"数值不符: 输出 {o} vs 期望 {e}"}


def score_json_field(output: str, expected: str, **_: Any) -> dict:
    """expected 为 JSON 子集，检查输出 JSON 中对应字段值一致。"""
    try:
        out_obj = json.loads(output)
        exp_obj = json.loads(expected)
    except (json.JSONDecodeError, TypeError) as e:
        return {"score": 0.0, "passed": False, "reason": f"JSON 解析失败: {e}"}
    if not isinstance(exp_obj, dict) or not isinstance(out_obj, dict):
        return {"score": 0.0, "passed": False, "reason": "输出与期望都需为 JSON 对象"}
    missing = {k: v for k, v in exp_obj.items() if out_obj.get(k) != v}
    passed = not missing
    return {"score": 1.0 if passed else 0.0, "passed": passed,
            "reason": "所有字段匹配" if passed else f"字段不匹配: {json.dumps(missing, ensure_ascii=False)}"}


RULE_EVALUATORS = {
    "exact": score_exact,
    "contains": score_contains,
    "regex": score_regex,
    "numeric": score_numeric,
    "json_field": score_json_field,
}
