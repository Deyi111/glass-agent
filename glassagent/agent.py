"""概念 6：主循环（Agent Loop）。

把前面五个部件串成一个闭环：
    装配上下文 -> 询问模型 -> 执行工具 -> 把观察写回历史 -> 重复，直到收尾。

整个循环没有任何神秘之处：它就是一个带预算上限的 while 循环。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .context import ContextAssembler
from .model import Model, ModelResponse
from .sandbox import WorkspaceFence, build_tools
from .schema import ToolError, ToolRegistry, parse_tool_arguments
from .trace import EventLedger


@dataclass
class AgentConfig:
    """预算即安全边界：没有上限的循环可能烧光 token 或反复改坏文件。"""

    max_turns: int = 10
    max_tool_calls: int = 20


@dataclass
class AgentResult:
    """一次运行的完整产物：回答、统计、事件账本、对话历史。"""

    answer: str
    turns: int
    tool_calls: int
    ledger: EventLedger
    history: list[dict[str, Any]] = field(default_factory=list)


class Agent:
    """最小可运行的编程 Agent。"""

    def __init__(
        self,
        fence: WorkspaceFence,
        model: Model,
        config: AgentConfig | None = None,
        ledger: EventLedger | None = None,
    ) -> None:
        self.fence = fence
        self.model = model
        self.config = config or AgentConfig()
        self.ledger = ledger or EventLedger()
        self.registry: ToolRegistry = build_tools(fence)
        self.assembler = ContextAssembler(fence, self.registry)

    def run(self, goal: str) -> AgentResult:
        """围绕用户目标运行主循环，返回结构化结果。"""
        history: list[dict[str, Any]] = []
        tool_call_count = 0
        turns_used = 0
        final_answer = "（未产生最终回答）"

        for turn in range(1, self.config.max_turns + 1):
            turns_used = turn
            messages = self.assembler.build_messages(goal, history, self.config.max_turns)
            self.ledger.record(turn, "turn_start", f"第 {turn} 轮，历史 {len(history)} 条")

            try:
                response: ModelResponse = self.model.complete(messages, self.registry.schemas())
            except Exception as exc:  # noqa: BLE001 - 把模型故障也记进账本
                final_answer = f"模型调用失败：{type(exc).__name__}: {exc}"
                self.ledger.record(turn, "error", final_answer)
                break

            assistant_msg: dict[str, Any] = {
                "role": "assistant",
                "content": response.content,
            }
            if response.tool_calls:
                assistant_msg["tool_calls"] = response.tool_calls
            history.append(assistant_msg)

            summary = response.content.strip().replace("\n", " ")[:100]
            self.ledger.record(
                turn,
                "model_response",
                f"工具调用 {len(response.tool_calls)} 个" + (f"｜{summary}" if summary else ""),
            )

            if not response.tool_calls:
                final_answer = response.content.strip() or "（模型返回了空回答）"
                self.ledger.record(turn, "finish", "任务结束，输出最终回答")
                break

            for call in response.tool_calls:
                if tool_call_count >= self.config.max_tool_calls:
                    final_answer = f"达到最大工具调用次数（{self.config.max_tool_calls}），已安全停止"
                    self.ledger.record(turn, "finish", final_answer)
                    return AgentResult(final_answer, turns_used, tool_call_count, self.ledger, history)

                tool_call_count += 1
                call_id = call.get("id", f"call_{tool_call_count:03d}")
                func = call.get("function") or {}
                name = func.get("name", "")
                raw_args = func.get("arguments", "{}")

                try:
                    arguments = parse_tool_arguments(raw_args)
                except ToolError as exc:
                    observation = f"[工具错误] {exc}"
                    self.ledger.record(turn, "tool_call", f"{name}（参数解析失败）")
                else:
                    self.ledger.record(
                        turn, "tool_call", f"{name}({_compact(arguments)})"
                    )
                    observation = self.registry.call(name, arguments)

                self.ledger.record(
                    turn,
                    "tool_result",
                    f"<- {name}：{observation.strip().replace(chr(10), ' ')[:120]}",
                )
                history.append(
                    {
                        "role": "tool",
                        "tool_call_id": call_id,
                        "name": name,
                        "content": observation,
                    }
                )
        else:
            final_answer = f"达到最大轮数预算（{self.config.max_turns}），已安全停止"
            self.ledger.record(turns_used, "finish", final_answer)

        return AgentResult(final_answer, turns_used, tool_call_count, self.ledger, history)


def _compact(arguments: dict[str, Any]) -> str:
    """把参数压缩成一行便于日志阅读。"""
    parts = []
    for key, value in arguments.items():
        text = str(value).replace("\n", " ")
        parts.append(f"{key}={text[:60]!r}")
    return ", ".join(parts)
