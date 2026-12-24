"""概念 3：上下文装配器（Context Assembler）。

模型本身没有记忆，每一轮都要把「我是谁、能用什么、发生过什么」重新装箱。
本模块负责动态拼装系统提示词，并在历史过长时做安全裁剪。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .sandbox import IGNORED_DIRS, WorkspaceFence
from .schema import ToolRegistry

MAX_HISTORY_MESSAGES = 12
MAX_OBSERVATION_CHARS = 4000


class ContextAssembler:
    """把工作区状态、工具清单和对话历史装成模型消息列表。"""

    def __init__(
        self,
        fence: WorkspaceFence,
        registry: ToolRegistry,
        *,
        max_history: int = MAX_HISTORY_MESSAGES,
        max_observation_chars: int = MAX_OBSERVATION_CHARS,
    ) -> None:
        self.fence = fence
        self.registry = registry
        self.max_history = max_history
        self.max_observation_chars = max_observation_chars

    def workspace_map(self, limit: int = 40) -> str:
        """生成当前工作区的文件清单，让模型知道「手里有哪些文件」。"""
        items: list[str] = []
        for entry in sorted(self.fence.root.rglob("*")):
            parts = entry.relative_to(self.fence.root).parts
            if any(part in IGNORED_DIRS for part in parts):
                continue
            rel = Path(*parts).as_posix()
            items.append(rel + ("/" if entry.is_dir() else ""))
            if len(items) >= limit:
                items.append("...[仅展示前 40 项]")
                break
        return "\n".join(items) if items else "(空目录)"

    def system_prompt(self, goal: str, max_turns: int) -> str:
        """按当前工作区与工具集动态生成角色说明。"""
        tool_lines = "\n".join(
            f"- {schema['function']['name']}：{schema['function']['description']}"
            for schema in self.registry.schemas()
        )
        return (
            "你是 GlassAgent，一个运行在受限工作区内的编程助手。\n"
            "工作规则：\n"
            "1. 只能使用已声明的工具；不要臆造文件内容，先读再改。\n"
            "2. 修改代码前先定位到精确片段，使用 edit_file 做最小改动。\n"
            "3. 改完代码后应运行测试命令验证，再根据输出决定下一步。\n"
            "4. 如果工具报错，阅读错误信息并修正参数，不要重复无效调用。\n"
            "5. 任务完成后用简洁中文总结改了什么、验证结果如何。\n\n"
            f"当前用户目标：{goal}\n"
            f"最大轮数预算：{max_turns}\n\n"
            f"工作区文件地图：\n{self.workspace_map()}\n\n"
            f"可用工具：\n{tool_lines}"
        )

    def _trim_history(self, history: list[dict[str, Any]]) -> tuple[str, list[dict[str, Any]]]:
        """裁剪历史，并避免截断后出现孤立的 tool 消息（协议要求成对）。"""
        cleaned: list[dict[str, Any]] = []
        for msg in history:
            item = dict(msg)
            if item.get("role") == "tool" and isinstance(item.get("content"), str):
                content = item["content"]
                if len(content) > self.max_observation_chars:
                    item["content"] = (
                        content[: self.max_observation_chars]
                        + f"\n...[观察内容已截断，共 {len(content)} 字符]"
                    )
            cleaned.append(item)

        if len(cleaned) <= self.max_history:
            return "", cleaned

        start = len(cleaned) - self.max_history
        tail = cleaned[start:]
        # tool 消息必须紧跟带 tool_calls 的 assistant 消息；向前对齐到最近的 assistant
        for index, msg in enumerate(tail):
            if msg.get("role") == "assistant" and msg.get("tool_calls"):
                tail = tail[index:]
                start += index
                break
        else:
            # 找不到配套 assistant，则丢弃所有开头的 tool 消息
            while tail and tail[0].get("role") == "tool":
                tail.pop(0)
                start += 1

        notice = f"[上下文裁剪：早期的 {start} 条历史已折叠，不影响当前工作区状态]"
        return notice, tail

    def build_messages(
        self,
        goal: str,
        history: list[dict[str, Any]],
        max_turns: int = 10,
    ) -> list[dict[str, Any]]:
        """输出可直接发给模型 /chat/completions 的 messages 列表。"""
        notice, kept = self._trim_history(history)
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": self.system_prompt(goal, max_turns)}
        ]
        if notice:
            messages.append({"role": "system", "content": notice})
        messages.extend(kept)
        if not kept:
            messages.append({"role": "user", "content": goal})
        return messages
