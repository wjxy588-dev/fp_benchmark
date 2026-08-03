from .base import AgentResponse, BaseAgent
from .demo_agent import DemoAgent
from .http_agent import HttpAgent

REGISTRY = {
    "http": HttpAgent,
    "demo": DemoAgent,
}


def build_agent(agent_type: str, config: dict) -> BaseAgent:
    cls = REGISTRY.get(agent_type)
    if cls is None:
        raise ValueError(f"未知 agent 类型: {agent_type}")
    return cls(config)
