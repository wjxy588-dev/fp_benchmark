"""评测运行引擎：并发执行用例、采集过程指标、调用评分器、结果落库。"""
import asyncio
import json

from . import db
from .agents import build_agent
from .evaluators import run_evaluators

# 运行中的 run_id -> 进度信息，供前端轮询
PROGRESS: dict[int, dict] = {}


async def _eval_one(agent, case: dict, evaluators: list[str], judge_config: dict) -> dict:
    meta = json.loads(case.get("meta") or "{}")
    resp = await agent.invoke(case["input"], meta)
    scores, aggregate = {}, None
    if not resp.error:
        r = await run_evaluators(
            evaluators,
            output=resp.output,
            expected=case.get("expected") or "",
            input_text=case["input"],
            judge_rubric=case.get("judge_rubric") or "",
            judge_config=judge_config,
        )
        scores, aggregate = r["scores"], r["aggregate"]
    return {
        "output": resp.output,
        "trajectory": resp.trajectory,
        "latency_ms": resp.latency_ms,
        "prompt_tokens": resp.prompt_tokens,
        "completion_tokens": resp.completion_tokens,
        "tool_calls": resp.tool_calls,
        "steps": resp.steps,
        "error": resp.error,
        "scores": scores,
        "aggregate_score": aggregate,
    }


async def run_evaluation(run_id: int, concurrency: int = 4, judge_config: dict | None = None):
    run = db.q1("SELECT * FROM runs WHERE id=?", (run_id,))
    if not run:
        return
    agent_row = db.q1("SELECT * FROM agents WHERE id=?", (run["agent_id"],))
    cases = db.q("SELECT * FROM cases WHERE dataset_id=? ORDER BY id", (run["dataset_id"],))
    evaluators = json.loads(run["evaluators"])

    db.execute("UPDATE runs SET status='running' WHERE id=?", (run_id,))
    PROGRESS[run_id] = {"total": len(cases), "done": 0, "failed": 0}

    try:
        agent = build_agent(agent_row["type"], json.loads(agent_row["config"] or "{}"))
    except Exception as e:  # noqa: BLE001
        db.execute("UPDATE runs SET status='failed', error=? WHERE id=?", (str(e), run_id))
        PROGRESS.pop(run_id, None)
        return

    sem = asyncio.Semaphore(max(1, concurrency))

    async def worker(case: dict):
        async with sem:
            try:
                result = await _eval_one(agent, case, evaluators, judge_config or {})
            except Exception as e:  # noqa: BLE001
                result = {"output": "", "trajectory": [], "latency_ms": 0,
                          "prompt_tokens": 0, "completion_tokens": 0, "tool_calls": 0,
                          "steps": 0, "error": f"评测异常: {e}", "scores": {},
                          "aggregate_score": None}
            db.execute(
                """INSERT INTO results
                   (run_id, case_id, output, trajectory, latency_ms, prompt_tokens,
                    completion_tokens, tool_calls, steps, error, scores, aggregate_score, created_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (run_id, case["id"], result["output"], db.dumps(result["trajectory"]),
                 result["latency_ms"], result["prompt_tokens"], result["completion_tokens"],
                 result["tool_calls"], result["steps"], result["error"],
                 db.dumps(result["scores"]), result["aggregate_score"], db.now()),
            )
            PROGRESS[run_id]["done"] += 1
            if result["error"]:
                PROGRESS[run_id]["failed"] += 1

    try:
        await asyncio.gather(*(worker(c) for c in cases))
        db.execute("UPDATE runs SET status='completed', finished_at=? WHERE id=?",
                   (db.now(), run_id))
    except Exception as e:  # noqa: BLE001
        db.execute("UPDATE runs SET status='failed', error=? WHERE id=?", (str(e), run_id))
    finally:
        PROGRESS.pop(run_id, None)


def get_progress(run_id: int) -> dict | None:
    return PROGRESS.get(run_id)
