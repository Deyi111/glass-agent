"""GlassAgent：透明到一眼看穿的最小编程 Agent 教学项目。"""

from .agent import Agent, AgentConfig, AgentResult
from .context import ContextAssembler
from .demo import run_demo
from .model import ModelResponse, OpenAIChatModel, ScriptedModel
from .sandbox import WorkspaceFence, build_tools
from .schema import ToolError, ToolRegistry
from .trace import EventLedger

__version__ = "0.1.0"

__all__ = [
    "Agent",
    "AgentConfig",
    "AgentResult",
    "ContextAssembler",
    "EventLedger",
    "ModelResponse",
    "OpenAIChatModel",
    "ScriptedModel",
    "ToolError",
    "ToolRegistry",
    "WorkspaceFence",
    "build_tools",
    "run_demo",
]
