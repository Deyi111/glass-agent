# 第 5 章：模型后端（Model Backend）

> 对应源码：`glassagent/model.py`（182 行）

## 要解决什么问题

教学项目有个很现实的矛盾：接真实大模型，读者要有 Key、要花钱、要联网；不接真实模型，又怕变成「假演示」。

GlassAgent 的解法是**统一协议 + 双实现**。

## 一个只有三个字段的响应

`Model` 协议只要求实现一个方法：

```python
def complete(self, messages, tools) -> ModelResponse
```

`ModelResponse` 也只有三样东西：`content`（模型说的话）、`tool_calls`（模型要求调用的工具）、`finish_reason`（结束原因）。

上层 `Agent` 只面向这个协议编程，**完全不知道**背后是远程大模型还是本地剧本。这就是「可插拔」的全部秘密，不需要抽象工厂，也不需要依赖注入框架。

## 实现 A：OpenAIChatModel

用标准库 `urllib.request` 向 `{base_url}/chat/completions` 发 POST：

- 请求头带 `Authorization: Bearer <key>` 与 `Content-Type`；
- 请求体带 `model`、`messages`、`temperature: 0`，以及 `tools` 与 `tool_choice: "auto"`；
- 响应取 `choices[0].message`，拆出 `content` 与 `tool_calls`；
- HTTP 错误时读取响应体前 500 字符给出可读报错，而不是抛一个难懂的异常。

把 `OPENAI_BASE_URL` 换成 DeepSeek、Qwen、Kimi 或本地 Ollama 的地址，代码一行都不用改。

## 实现 B：ScriptedModel（离线剧本）

剧本是一个列表，每一项两种写法：

```json
[
  {
    "note": "先看看工作区里有哪些文件。",
    "tool": "list_files",
    "arguments": {"path": "."}
  },
  {
    "note": "读一下 calculator.py。",
    "tool": "read_file",
    "arguments": {"path": "calculator.py"}
  },
  {
    "answer": "我找到了除零问题并修复了它。"
  }
]
```

`ScriptedModel.complete()` 每次消费一项，输出与真实模型**完全同构**的 `ModelResponse`（包括自动编号的 `tool_call_id`）。因此演示中每一次文件读取、diff 生成、单元测试执行都是真的，只是「决定下一步做什么」这一步由剧本给定。

这带来三个好处：零 Key 可复现、测试完全确定、还能用 `--script` 自己编排任意教学场景。

**诚实性护栏**：剧本是固定台词，如果不加检查，就算工具全失败了也会照念「已完成修复」——这在 Windows 上真的发生过。`ScriptedModel(..., refuse_false_success=True)` 会在输出最终回答前检查对话历史里的工具观察，一旦出现 `[工具错误]`、`[工具执行失败]`、`[命令超时]` 或非零退出码，就改为如实汇报失败，而不是假装成功。内置演示默认开启这一模式。这也是一个很值得讲给读者的设计原则：**观察结果必须能约束模型的结论，哪怕模型是剧本。**

## 动手实验

用上面的 JSON 存成 `my-script.json`，指向一个自己的目录跑：

```bash
python3 -m glassagent run "演示自定义剧本" --workspace /tmp/demo --script my-script.json
```

或者给 `Model` 协议加一个 `stream=True` 的实现，打印逐字输出。
