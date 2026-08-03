"""种子脚本：初始化 demo 数据集 + demo agent，便于开箱体验。

用法: .venv/bin/python scripts/seed_demo.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.app import db  # noqa: E402

CASES = [
    {"input": "What is the capital of France?", "expected": "Paris",
     "tags": ["知识问答"], "judge_rubric": "回答出 Paris/巴黎 即可"},
    {"input": "法国的首都是哪里？", "expected": "巴黎",
     "tags": ["知识问答", "中文"], "judge_rubric": "回答出巴黎即可"},
    {"input": "计算 12 × 8 等于多少？", "expected": "96",
     "tags": ["数学计算"], "judge_rubric": "结果为 96"},
    {"input": "What is 25 * 4?", "expected": "100",
     "tags": ["数学计算", "英文"], "judge_rubric": "结果为 100"},
    {"input": "世界上最高的山是哪座？", "expected": "珠穆朗玛峰",
     "tags": ["知识问答", "中文"], "judge_rubric": "回答珠穆朗玛峰即可"},
    {"input": "What is the highest mountain in the world?", "expected": "Everest",
     "tags": ["知识问答", "英文"], "judge_rubric": "回答 Mount Everest 即可"},
    {"input": "1+1 等于几？", "expected": "2",
     "tags": ["数学计算"], "judge_rubric": "结果为 2"},
    {"input": "请写一首关于秋天的短诗。", "expected": "",
     "tags": ["创意写作", "中文"], "judge_rubric": "内容与秋天相关、有诗歌形式即可得高分"},
]


def main():
    db.init_db()
    if db.q1("SELECT id FROM datasets WHERE name='demo-benchmark'"):
        print("demo 数据已存在，跳过")
        return

    ds_id = db.execute(
        "INSERT INTO datasets (name, description, created_at) VALUES (?,?,?)",
        ("demo-benchmark", "内置演示数据集：知识问答 / 数学计算 / 创意写作", db.now()))
    for c in CASES:
        db.execute(
            """INSERT INTO cases (dataset_id, input, expected, judge_rubric, tags, meta, created_at)
               VALUES (?,?,?,?,?,?,?)""",
            (ds_id, c["input"], c["expected"], c["judge_rubric"],
             db.dumps(c["tags"]), "{}", db.now()))
    db.execute(
        "INSERT INTO agents (name, type, config, created_at) VALUES (?,?,?,?)",
        ("demo-agent", "demo", "{}", db.now()))
    print(f"已创建数据集 demo-benchmark（{len(CASES)} 条用例）与 demo-agent")


if __name__ == "__main__":
    main()
