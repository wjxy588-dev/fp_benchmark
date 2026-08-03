"""SQLite 数据层：schema 初始化 + 轻量数据访问助手。"""
import json
import sqlite3
import threading
import time
from pathlib import Path

DB_PATH = Path(__file__).resolve().parents[2] / "data" / "benchmark.db"

_local = threading.local()

SCHEMA = """
CREATE TABLE IF NOT EXISTS datasets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    description TEXT DEFAULT '',
    created_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS cases (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    dataset_id INTEGER NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    input TEXT NOT NULL,                -- 用户指令 / 任务描述
    expected TEXT DEFAULT '',           -- 参考答案（规则评分用）
    judge_rubric TEXT DEFAULT '',       -- LLM-as-Judge 评分标准
    tags TEXT DEFAULT '[]',             -- JSON array，维度标签
    meta TEXT DEFAULT '{}',             -- JSON object，附加信息（允许的tools等）
    created_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS agents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    type TEXT NOT NULL DEFAULT 'http',  -- http | demo
    config TEXT DEFAULT '{}',           -- JSON: endpoint/headers/model 等
    created_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    dataset_id INTEGER NOT NULL REFERENCES datasets(id),
    agent_id INTEGER NOT NULL REFERENCES agents(id),
    evaluators TEXT NOT NULL,           -- JSON array: ["exact","contains","regex","llm_judge"]
    status TEXT NOT NULL DEFAULT 'pending',  -- pending|running|completed|failed
    error TEXT DEFAULT '',
    created_at REAL NOT NULL,
    finished_at REAL
);

CREATE TABLE IF NOT EXISTS results (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    case_id INTEGER NOT NULL REFERENCES cases(id),
    output TEXT DEFAULT '',             -- agent 最终输出
    trajectory TEXT DEFAULT '[]',       -- JSON array of steps (thought/tool_call/observation)
    latency_ms REAL DEFAULT 0,
    prompt_tokens INTEGER DEFAULT 0,
    completion_tokens INTEGER DEFAULT 0,
    tool_calls INTEGER DEFAULT 0,
    steps INTEGER DEFAULT 0,
    error TEXT DEFAULT '',
    scores TEXT DEFAULT '{}',           -- JSON: {evaluator: {score, passed, reason}}
    aggregate_score REAL,               -- 综合分 0~1
    human_score REAL,                   -- 人工评分 0~5
    human_note TEXT DEFAULT '',
    created_at REAL NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_results_run ON results(run_id);
CREATE INDEX IF NOT EXISTS idx_cases_dataset ON cases(dataset_id);
"""


def conn() -> sqlite3.Connection:
    if not hasattr(_local, "c") or _local.c is None:
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        _local.c = sqlite3.connect(str(DB_PATH), check_same_thread=False)
        _local.c.row_factory = sqlite3.Row
        _local.c.execute("PRAGMA journal_mode=WAL")
        _local.c.execute("PRAGMA foreign_keys=ON")
    return _local.c


def init_db():
    conn().executescript(SCHEMA)
    conn().commit()


def q(sql: str, args: tuple = ()) -> list[dict]:
    cur = conn().execute(sql, args)
    return [dict(r) for r in cur.fetchall()]


def q1(sql: str, args: tuple = ()) -> dict | None:
    rows = q(sql, args)
    return rows[0] if rows else None


def execute(sql: str, args: tuple = ()) -> int:
    cur = conn().execute(sql, args)
    conn().commit()
    return cur.lastrowid


def dumps(obj) -> str:
    return json.dumps(obj, ensure_ascii=False)


def now() -> float:
    return time.time()
