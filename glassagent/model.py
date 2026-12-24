"""概念 5：可插拔模型后端（Model Backend）。

上层 Agent 只认一个统一接口 complete()，不关心背后是真实大模型
还是离线剧本。这样既方便切换 DeepSeek / Qwen / Ollama，
也让没有 API Key 的人能完整跑通并测试整个项目。
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass
class ModelResponse:
    """模型一轮输出：可能说话，也可能要求调用工具，或两者都有。"""

    content: str = ""
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    finish_reason: str = "stop"


class Model(Protocol):
    """所有模型后端共同遵守的最小协议。"""

    def complete(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> ModelResponse: ...


class OpenAIChatModel:
    """通过标准库 HTTP 调用任意 OpenAI 兼容的 /chat/completions 接口。"""

    def __init__(
        self,
        *,
        model: str | None = None,
        base_url: str | None = None,
        api_key: str | None = None,
        timeout: int = 60,
    ) -> None:
        self.model = model or os.getenv("GLASS_MODEL", "gpt-4o-mini")
        self.base_url = (base_url or os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")).rstrip("/")
        self.api_key = api_key or os.getenv("OPENAI_API_KEY", "")
        self.timeout = timeout

    def complete(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> ModelResponse:
        if not self.api_key:
            raise RuntimeError("缺少 API Key：请设置环境变量 OPENAI_API_KEY")

        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": 0,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"

        request = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                body = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:500]
            raise RuntimeError(f"模型接口返回 HTTP {exc.code}：{detail}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"无法连接模型接口：{exc.reason}") from exc
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"模型响应不是合法 JSON：{exc}") from exc

        try:
            choice = body["choices"][0]
            message = choice["message"]
        except (KeyError, IndexError) as exc:
            raise RuntimeError(f"模型响应结构异常：{str(body)[:300]}") from exc

        return ModelResponse(
            content=message.get("content") or "",
            tool_calls=message.get("tool_calls") or [],
            finish_reason=choice.get("finish_reason") or "stop",
        )


class ScriptedModel:
    """离线演示模型：按预设剧本逐轮产出工具调用或最终回答。

    剧本每一项有两种写法：
      {"tool": "read_file", "arguments": {"path": "calculator.py"}, "note": "..."}
      {"answer": "我修复了……", "note": "..."}
    note 会作为 assistant 的 content，模拟模型边说边做。
    """

    def __init__(self, script: list[dict[str, Any]]) -> None:
        self.script = list(script)
        self.cursor = 0
        self.seen_messages: list[dict[str, Any]] = []

    def remaining(self) -> int:
        return max(0, len(self.script) - self.cursor)

    def complete(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> ModelResponse:
        self.seen_messages = messages
        if self.cursor >= len(self.script):
            return ModelResponse(content="（演示剧本已结束）", finish_reason="stop")

        item = self.script[self.cursor]
        self.cursor += 1
        note = item.get("note", "")
        if "tool" in item:
            call = {
                "id": f"call_{self.cursor:03d}",
                "type": "function",
                "function": {
                    "name": item["tool"],
                    "arguments": json.dumps(item.get("arguments", {}), ensure_ascii=False),
                },
            }
            return ModelResponse(content=note, tool_calls=[call], finish_reason="tool_calls")
        return ModelResponse(content=item.get("answer", note), finish_reason="stop")
