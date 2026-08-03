# AgentBench · 智能体评测平台

面向通用 LLM Agent 的评测平台：数据集管理、多评分器自动评测、过程指标采集、人工标注与多运行对比。

## 功能

- **数据集管理**：创建数据集，批量导入评测用例（输入 / 参考答案 / judge 评分标准 / 标签）
- **Agent 接入**：
  - `http`：评测任何暴露 HTTP 接口的 Agent（可配置请求模板与响应字段映射）
  - `demo`：内置模拟 ReAct Agent，无需 API key 即可体验全流程
- **评分器**：
  - 规则类：`exact` / `contains` / `regex` / `numeric` / `json_field`
  - `llm_judge`：LLM-as-Judge（OpenAI 兼容接口，0-5 分 + 理由；未配置 key 时自动降级为离线启发式）
- **过程指标**：延迟、prompt/completion token、工具调用次数、执行步数、完整轨迹（思考/工具调用/观察）
- **人工标注**：结果详情页 0-5 星标注 + 备注
- **统计与对比**：按评分器 / 标签聚合，多运行横向对比图表

## 快速开始

```bash
# 安装依赖（已在 .venv 中装好可跳过）
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt

# 初始化 demo 数据
.venv/bin/python scripts/seed_demo.py

# 启动服务
.venv/bin/python -m uvicorn backend.app.main:app --host 0.0.0.0 --port 8000
```

打开 http://localhost:8000 即可使用。

## LLM-as-Judge 配置

环境变量（或在发起评测页面填写）：

```bash
export JUDGE_API_KEY=sk-...
export JUDGE_BASE_URL=https://api.openai.com/v1   # 任意 OpenAI 兼容端点
export JUDGE_MODEL=gpt-4o-mini
```

## 接入你自己的 Agent

实现一个 HTTP 接口，注册为 `http` 类型 Agent：

```
POST <endpoint>
{"input": "任务描述", "meta": {...}}

→ 响应 JSON:
{
  "output": "最终回答",
  "trajectory": [{"type": "thought|tool_call|observation|final_answer", ...}],
  "usage": {"prompt_tokens": 123, "completion_tokens": 45},
  "tool_calls": 2
}
```

请求体结构与响应字段名均可在 Agent 配置中通过 `request_template` / `response_map` 自定义。

## API 一览

| 方法 | 路径 | 说明 |
|---|---|---|
| GET/POST | `/api/datasets` | 数据集列表 / 创建 |
| GET/POST | `/api/datasets/{id}/cases` | 用例列表 / 批量导入 |
| GET/POST | `/api/agents` | Agent 列表 / 注册 |
| GET/POST | `/api/runs` | 运行列表 / 发起评测 |
| GET | `/api/runs/{id}/summary` | 运行汇总统计 |
| GET | `/api/runs/{id}/results` | 结果明细 |
| POST | `/api/results/{id}/annotate` | 人工标注 |
| GET | `/api/compare?ids=1,2` | 多运行对比 |

交互式 API 文档：http://localhost:8000/docs

## 目录结构

```
backend/app/
  db.py            SQLite 数据层
  schemas.py       请求模型
  runner.py        评测引擎（并发执行 + 指标采集）
  agents/          Agent 适配器（http / demo）
  evaluators/      规则评分器 + LLM-as-Judge
  routes/          REST API
frontend/          Dashboard 单页应用（原生 JS + Chart.js）
scripts/seed_demo.py  demo 数据种子
data/              SQLite 数据库（运行时生成）
```
