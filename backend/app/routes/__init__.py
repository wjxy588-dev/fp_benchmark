"""API 路由：datasets / agents / runs / results / annotations / stats。"""
import asyncio
import json

from fastapi import APIRouter, BackgroundTasks, HTTPException

from .. import db
from ..evaluators import ALL_EVALUATORS
from ..runner import get_progress, run_evaluation
from ..schemas import (
    AgentCreate,
    AnnotateRequest,
    CasesBulkCreate,
    DatasetCreate,
    RunCreate,
)

router = APIRouter(prefix="/api")


# ---------- datasets & cases ----------

@router.get("/datasets")
def list_datasets():
    rows = db.q("""
        SELECT d.*, COUNT(c.id) AS case_count
        FROM datasets d LEFT JOIN cases c ON c.dataset_id = d.id
        GROUP BY d.id ORDER BY d.id DESC""")
    return rows


@router.post("/datasets", status_code=201)
def create_dataset(body: DatasetCreate):
    try:
        ds_id = db.execute(
            "INSERT INTO datasets (name, description, created_at) VALUES (?,?,?)",
            (body.name, body.description, db.now()))
    except Exception as e:  # noqa: BLE001
        raise HTTPException(400, f"创建数据集失败: {e}")
    return db.q1("SELECT * FROM datasets WHERE id=?", (ds_id,))


@router.get("/datasets/{ds_id}/cases")
def list_cases(ds_id: int):
    if not db.q1("SELECT id FROM datasets WHERE id=?", (ds_id,)):
        raise HTTPException(404, "数据集不存在")
    return db.q("SELECT * FROM cases WHERE dataset_id=? ORDER BY id", (ds_id,))


@router.post("/datasets/{ds_id}/cases", status_code=201)
def add_cases(ds_id: int, body: CasesBulkCreate):
    if not db.q1("SELECT id FROM datasets WHERE id=?", (ds_id,)):
        raise HTTPException(404, "数据集不存在")
    ids = []
    for c in body.cases:
        ids.append(db.execute(
            """INSERT INTO cases (dataset_id, input, expected, judge_rubric, tags, meta, created_at)
               VALUES (?,?,?,?,?,?,?)""",
            (ds_id, c.input, c.expected, c.judge_rubric,
             db.dumps(c.tags), db.dumps(c.meta), db.now())))
    return {"inserted": len(ids), "ids": ids}


@router.delete("/datasets/{ds_id}")
def delete_dataset(ds_id: int):
    db.execute("DELETE FROM cases WHERE dataset_id=?", (ds_id,))
    db.execute("DELETE FROM datasets WHERE id=?", (ds_id,))
    return {"ok": True}


# ---------- agents ----------

@router.get("/agents")
def list_agents():
    return db.q("SELECT * FROM agents ORDER BY id DESC")


@router.post("/agents", status_code=201)
def create_agent(body: AgentCreate):
    try:
        aid = db.execute(
            "INSERT INTO agents (name, type, config, created_at) VALUES (?,?,?,?)",
            (body.name, body.type, db.dumps(body.config), db.now()))
    except Exception as e:  # noqa: BLE001
        raise HTTPException(400, f"创建 agent 失败: {e}")
    return db.q1("SELECT * FROM agents WHERE id=?", (aid,))


@router.delete("/agents/{agent_id}")
def delete_agent(agent_id: int):
    db.execute("DELETE FROM agents WHERE id=?", (agent_id,))
    return {"ok": True}


# ---------- evaluators ----------

@router.get("/evaluators")
def list_evaluators():
    return {"evaluators": ALL_EVALUATORS}


# ---------- runs ----------

@router.get("/runs")
def list_runs():
    rows = db.q("""
        SELECT r.*, d.name AS dataset_name, a.name AS agent_name,
               (SELECT COUNT(*) FROM results x WHERE x.run_id=r.id) AS result_count,
               (SELECT ROUND(AVG(x.aggregate_score),4) FROM results x
                 WHERE x.run_id=r.id AND x.aggregate_score IS NOT NULL) AS avg_score
        FROM runs r
        JOIN datasets d ON d.id=r.dataset_id
        JOIN agents a ON a.id=r.agent_id
        ORDER BY r.id DESC""")
    for r in rows:
        prog = get_progress(r["id"])
        if prog:
            r["progress"] = prog
    return rows


@router.post("/runs", status_code=201)
def create_run(body: RunCreate, background_tasks: BackgroundTasks):
    if not db.q1("SELECT id FROM datasets WHERE id=?", (body.dataset_id,)):
        raise HTTPException(404, "数据集不存在")
    if not db.q1("SELECT id FROM agents WHERE id=?", (body.agent_id,)):
        raise HTTPException(404, "Agent 不存在")
    invalid = [e for e in body.evaluators if e not in ALL_EVALUATORS]
    if invalid:
        raise HTTPException(400, f"未知评分器: {invalid}，可选: {ALL_EVALUATORS}")
    run_id = db.execute(
        "INSERT INTO runs (name, dataset_id, agent_id, evaluators, created_at) VALUES (?,?,?,?,?)",
        (body.name, body.dataset_id, body.agent_id, db.dumps(body.evaluators), db.now()))
    background_tasks.add_task(run_evaluation, run_id, body.concurrency, body.judge_config)
    return db.q1("SELECT * FROM runs WHERE id=?", (run_id,))


@router.get("/runs/{run_id}")
def get_run(run_id: int):
    run = db.q1("""
        SELECT r.*, d.name AS dataset_name, a.name AS agent_name
        FROM runs r JOIN datasets d ON d.id=r.dataset_id
        JOIN agents a ON a.id=r.agent_id WHERE r.id=?""", (run_id,))
    if not run:
        raise HTTPException(404, "运行不存在")
    prog = get_progress(run_id)
    if prog:
        run["progress"] = prog
    return run


@router.post("/runs/{run_id}/retry")
def retry_run(run_id: int, background_tasks: BackgroundTasks):
    run = db.q1("SELECT * FROM runs WHERE id=?", (run_id,))
    if not run:
        raise HTTPException(404, "运行不存在")
    if run["status"] == "running":
        raise HTTPException(409, "运行进行中")
    db.execute("DELETE FROM results WHERE run_id=?", (run_id,))
    db.execute("UPDATE runs SET status='pending', error='', finished_at=NULL WHERE id=?", (run_id,))
    background_tasks.add_task(run_evaluation, run_id, 4, {})
    return {"ok": True}


# ---------- results & annotation ----------

@router.get("/runs/{run_id}/results")
def list_results(run_id: int):
    rows = db.q("""
        SELECT r.*, c.input, c.expected, c.judge_rubric, c.tags
        FROM results r JOIN cases c ON c.id=r.case_id
        WHERE r.run_id=? ORDER BY r.id""", (run_id,))
    for r in rows:
        r["scores"] = json.loads(r["scores"] or "{}")
        r["tags"] = json.loads(r["tags"] or "[]")
    return rows


@router.get("/results/{result_id}")
def get_result(result_id: int):
    r = db.q1("""
        SELECT r.*, c.input, c.expected, c.judge_rubric, c.tags
        FROM results r JOIN cases c ON c.id=r.case_id WHERE r.id=?""", (result_id,))
    if not r:
        raise HTTPException(404, "结果不存在")
    r["scores"] = json.loads(r["scores"] or "{}")
    r["trajectory"] = json.loads(r["trajectory"] or "[]")
    r["tags"] = json.loads(r["tags"] or "[]")
    return r


@router.post("/results/{result_id}/annotate")
def annotate(result_id: int, body: AnnotateRequest):
    if not db.q1("SELECT id FROM results WHERE id=?", (result_id,)):
        raise HTTPException(404, "结果不存在")
    db.execute("UPDATE results SET human_score=?, human_note=? WHERE id=?",
               (body.human_score, body.human_note, result_id))
    return {"ok": True}


# ---------- stats & compare ----------

def _run_summary(run_id: int) -> dict:
    run = db.q1("""
        SELECT r.*, d.name AS dataset_name, a.name AS agent_name
        FROM runs r JOIN datasets d ON d.id=r.dataset_id
        JOIN agents a ON a.id=r.agent_id WHERE r.id=?""", (run_id,))
    if not run:
        raise HTTPException(404, f"运行 {run_id} 不存在")
    results = db.q("SELECT * FROM results WHERE run_id=?", (run_id,))
    n = len(results)
    agg = [r["aggregate_score"] for r in results if r["aggregate_score"] is not None]
    human = [r["human_score"] for r in results if r["human_score"] is not None]
    errors = sum(1 for r in results if r["error"])

    # 按评分器统计通过率
    per_eval: dict[str, dict] = {}
    for r in results:
        for name, s in json.loads(r["scores"] or "{}").items():
            st = per_eval.setdefault(name, {"total": 0, "passed": 0, "score_sum": 0.0})
            st["total"] += 1
            st["passed"] += 1 if s.get("passed") else 0
            st["score_sum"] += s.get("score") or 0.0
    evaluator_stats = {
        name: {
            "pass_rate": round(st["passed"] / st["total"], 4) if st["total"] else 0,
            "avg_score": round(st["score_sum"] / st["total"], 4) if st["total"] else 0,
        }
        for name, st in per_eval.items()
    }

    # 按 tag 统计
    per_tag: dict[str, dict] = {}
    for r in results:
        case = db.q1("SELECT tags FROM cases WHERE id=?", (r["case_id"],))
        for tag in json.loads((case or {}).get("tags") or "[]"):
            st = per_tag.setdefault(tag, {"total": 0, "score_sum": 0.0, "cnt": 0})
            st["total"] += 1
            if r["aggregate_score"] is not None:
                st["score_sum"] += r["aggregate_score"]
                st["cnt"] += 1
    tag_stats = {t: {"count": st["total"],
                     "avg_score": round(st["score_sum"] / st["cnt"], 4) if st["cnt"] else None}
                 for t, st in per_tag.items()}

    return {
        "run": run,
        "total": n,
        "errors": errors,
        "avg_score": round(sum(agg) / len(agg), 4) if agg else None,
        "pass_rate": round(sum(1 for s in agg if s >= 0.6) / len(agg), 4) if agg else None,
        "avg_human_score": round(sum(human) / len(human), 2) if human else None,
        "human_annotated": len(human),
        "avg_latency_ms": round(sum(r["latency_ms"] for r in results) / n, 1) if n else 0,
        "total_tokens": sum(r["prompt_tokens"] + r["completion_tokens"] for r in results),
        "avg_tool_calls": round(sum(r["tool_calls"] for r in results) / n, 2) if n else 0,
        "avg_steps": round(sum(r["steps"] for r in results) / n, 2) if n else 0,
        "evaluator_stats": evaluator_stats,
        "tag_stats": tag_stats,
    }


@router.get("/runs/{run_id}/summary")
def run_summary(run_id: int):
    return _run_summary(run_id)


@router.get("/compare")
def compare_runs(ids: str):
    """对比多个 run：/api/compare?ids=1,2,3"""
    run_ids = [int(x) for x in ids.split(",") if x.strip().isdigit()]
    if not run_ids:
        raise HTTPException(400, "请提供 ids 参数，如 ?ids=1,2")
    return {"runs": [_run_summary(i) for i in run_ids]}
