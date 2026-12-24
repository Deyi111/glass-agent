"""概念 1：工具契约（Tool Contract）。

把普通 Python 函数变成「模型看得懂的说明书」。
核心思想：不使用任何第三方框架，只用 inspect + 类型注解，
自动生成 OpenAI 兼容的 function calling JSON Schema。
"""

from __future__ import annotations

import inspect
import json
from dataclasses import dataclass, field
from typing import Any, Callable

# Python 类型 -> JSON Schema 类型的最小映射表
_TYPE_MAP: dict[type, str] = {
    str: "string",
    int: "integer",
    float: "number",
    bool: "boolean",
    list: "array",
    dict: "object",
}


class ToolError(Exception):
    """工具调用过程中的可预期错误，会被转成观察反馈给模型。"""


@dataclass(frozen=True)
class ToolSpec:
    """一个工具的完整描述：名字、用途、参数 schema、执行函数。"""

    name: str
    description: str
    parameters: dict[str, Any]
    required: list[str]
    func: Callable[..., Any] = field(repr=False, compare=False)

    def to_schema(self) -> dict[str, Any]:
        """导出为模型接口要求的 JSON Schema 格式。"""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


class ToolRegistry:
    """工具注册表：登记、查询、执行工具。"""

    def __init__(self) -> None:
        self._specs: dict[str, ToolSpec] = {}

    def register(
        self,
        func: Callable[..., Any] | None = None,
        *,
        name: str | None = None,
        description: str | None = None,
    ) -> Any:
        """可作为装饰器使用：@registry.register 或 @registry.register(name="...")。"""

        def decorate(fn: Callable[..., Any]) -> Callable[..., Any]:
            tool_name = name or fn.__name__
            if tool_name in self._specs:
                raise ToolError(f"工具名重复注册：{tool_name}")

            doc = inspect.getdoc(fn) or ""
            tool_desc = description or (doc.splitlines()[0] if doc else "")
            if not tool_desc:
                tool_desc = tool_name

            signature = inspect.signature(fn)
            properties: dict[str, Any] = {}
            required: list[str] = []

            for param_name, param in signature.parameters.items():
                if param.kind in (
                    inspect.Parameter.VAR_POSITIONAL,
                    inspect.Parameter.VAR_KEYWORD,
                ):
                    raise ToolError(f"工具 {tool_name} 不支持 *args / **kwargs")

                annotation = param.annotation
                if annotation is inspect.Parameter.empty:
                    json_type = "string"
                else:
                    json_type = _TYPE_MAP.get(annotation, "string")

                properties[param_name] = {"type": json_type}
                if param.default is inspect.Parameter.empty:
                    required.append(param_name)

            spec = ToolSpec(
                name=tool_name,
                description=tool_desc,
                parameters={
                    "type": "object",
                    "properties": properties,
                    "required": required,
                    "additionalProperties": False,
                },
                required=required,
                func=fn,
            )
            self._specs[tool_name] = spec
            return fn

        if func is not None:
            return decorate(func)
        return decorate

    def schemas(self) -> list[dict[str, Any]]:
        """导出全部工具说明书，放进模型请求的 tools 字段。"""
        return [spec.to_schema() for spec in self._specs.values()]

    def names(self) -> list[str]:
        return list(self._specs.keys())

    def get(self, name: str) -> ToolSpec:
        if name not in self._specs:
            raise ToolError(f"未知工具：{name}。可用工具：{', '.join(self.names())}")
        return self._specs[name]

    def call(self, name: str, arguments: dict[str, Any] | None = None) -> str:
        """执行工具并把结果统一转成字符串，作为「观察」返回给模型。

        教学要点：这里刻意不把异常直接抛给主循环，而是转成文本观察。
        这样模型可以看见「文件不存在」「参数错误」，并自行纠正下一步动作。
        """
        args = arguments or {}
        try:
            spec = self.get(name)
            missing = [key for key in spec.required if key not in args]
            if missing:
                raise ToolError(f"缺少必填参数：{', '.join(missing)}")
            unexpected = [key for key in args if key not in spec.parameters["properties"]]
            if unexpected:
                raise ToolError(f"存在未声明参数：{', '.join(unexpected)}")
            result = spec.func(**args)
            return str(result)
        except ToolError as exc:
            return f"[工具错误] {exc}"
        except Exception as exc:  # noqa: BLE001 - 教学项目：把任何失败都变成可观察文本
            return f"[工具执行失败] {type(exc).__name__}: {exc}"


def parse_tool_arguments(raw: str) -> dict[str, Any]:
    """安全地解析模型给出的参数 JSON，失败时给出可读信息。"""
    if not raw or not raw.strip():
        return {}
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ToolError(f"参数不是合法 JSON：{exc}") from exc
    if not isinstance(parsed, dict):
        raise ToolError("参数必须是一个 JSON 对象")
    return parsed
