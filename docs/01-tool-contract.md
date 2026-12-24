# 第 1 章：工具契约（Tool Contract）

> 对应源码：`glassagent/schema.py`（162 行）

## 要解决什么问题

大模型本身不能读写你的硬盘，它只能输出文本。所谓「Agent 会调工具」，本质上是双方约定了一个**文本协议**：

1. 我们把「有哪些函数、每个函数收什么参数」写成一份 JSON 说明书，放进请求里；
2. 模型按说明书输出一个 `tool_calls` 字段，点名要调哪个函数、参数是什么；
3. 我们的程序解析这段 JSON，执行对应的 Python 函数，再把结果塞回对话。

所以第一个要写的，不是 Agent，而是**把 Python 函数翻译成说明书的那一层**。

## 实现拆解

核心是 `ToolRegistry.register` 装饰器。它读取函数的三样东西：

| 来源 | 变成什么 |
|---|---|
| 函数名（或 `@register(name=...)`） | `function.name` |
| docstring 首行（或 `description=`） | `function.description` |
| `inspect.signature` 的参数名、类型注解、默认值 | `parameters.properties` 与 `parameters.required` |

类型映射只有一张极小的表 `_TYPE_MAP`：`str → string`、`int → integer`、`float → number`、`bool → boolean`、`list → array`、`dict → object`。没有注解的参数默认按 `string` 处理。

`ToolSpec.to_schema()` 输出的就是 OpenAI 兼容接口要求的格式：

```json
{
  "type": "function",
  "function": {
    "name": "edit_file",
    "description": "把文件中唯一出现的一段文本精确替换为另一段，并展示差异。",
    "parameters": {
      "type": "object",
      "properties": {
        "path": {"type": "string"},
        "old_text": {"type": "string"},
        "new_text": {"type": "string"}
      },
      "required": ["path", "old_text", "new_text"],
      "additionalProperties": false
    }
  }
}
```

## 两个容易忽略的设计

**第一，`additionalProperties: false` 不是可有可无。** 模型有时会自作主张多传一个参数，明确禁止未知键可以让校验提前失败，错误信息也更清楚。

**第二，`ToolRegistry.call()` 故意不把异常抛出主循环。** 它捕获所有异常并统一转成字符串：

```python
return f"[工具错误] {exc}"          # 参数/路径等可预期错误
return f"[工具执行失败] {type(exc).__name__}: {exc}"   # 其他异常
```

这是整个项目最重要的教学取舍之一：**对 Agent 来说，失败也是一种观察**。模型看到「文件不存在」「替换文本出现 3 次不够唯一」，才有机会自己改参数重试；如果异常直接把进程打崩，Agent 就没有自我修正的可能。

`parse_tool_arguments()` 负责把模型给的字符串安全解析成 dict，避免 `eval`。

## 动手实验

1. 在 `sandbox.py` 里新增一个 `@registry.register` 工具 `count_lines(path: str) -> str`，统计文件行数。
2. 在 `tests/test_schema.py` 里补一个断言：故意不传 `path` 时应返回包含「缺少必填参数」的观察。
3. 跑 `python3 -m unittest discover -s tests -v` 确认全绿。

下一章：工具已经能描述了，怎么防止它把文件改到工作区外面去？
