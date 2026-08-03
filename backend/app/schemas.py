"""Pydantic 请求/响应模型。"""
from typing import Any, Literal

from pydantic import BaseModel, Field


class DatasetCreate(BaseModel):
    name: str
    description: str = ""


class CaseCreate(BaseModel):
    input: str
    expected: str = ""
    judge_rubric: str = ""
    tags: list[str] = Field(default_factory=list)
    meta: dict[str, Any] = Field(default_factory=dict)


class CasesBulkCreate(BaseModel):
    cases: list[CaseCreate]


class AgentCreate(BaseModel):
    name: str
    type: Literal["http", "demo"] = "http"
    config: dict[str, Any] = Field(default_factory=dict)
    # http agent config 示例:
    # {"endpoint": "http://localhost:9000/chat", "headers": {"Authorization": "Bearer x"},
    #  "request_template": {"prompt": "{input}"}, "timeout_s": 120}


class RunCreate(BaseModel):
    name: str
    dataset_id: int
    agent_id: int
    evaluators: list[str] = Field(default_factory=lambda: ["exact", "contains"])
    concurrency: int = 4
    judge_config: dict[str, Any] = Field(default_factory=dict)
    # judge_config: {"base_url": "...", "api_key": "...", "model": "gpt-4o-mini"}


class AnnotateRequest(BaseModel):
    human_score: float = Field(ge=0, le=5)
    human_note: str = ""
