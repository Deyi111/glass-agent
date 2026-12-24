# 第 6 章：主循环（Agent Loop）

> 对应源码：`glassagent/agent.py`（145 行）

## 全部零件拼起来

把前五章的东西放到 `Agent.run(goal)` 里，整个 Agent 就成型了：

```
history = []
for turn in 1..max_turns:
    1. messages = 上下文装配器.build_messages(goal, history)
    2. response = 模型后端.complete(messages, 工具注册表.schemas())
    3. 把 assistant 消息写入 history，记入事件账本
    4. 如果 response.tool_calls 为空 → 这就是最终回答，收尾
    5. 否则逐个执行工具调用：
         parse_tool_arguments → registry.call → 把 tool 观察写入 history
    6. 进入下一轮
如果循环自然耗尽 → 报告「达到最大轮数预算，已安全停止」
```

就这么多。没有调度器、没有向量库、没有隐藏状态机——**一个带预算上限的 while 循环**。

## 三个关键设计

**预算即安全边界。** `AgentConfig` 同时限制 `max_turns`（默认 10）和 `max_tool_calls`（默认 20）。没有上限的循环可能反复调同一个工具、烧光 token 甚至反复改坏文件。

**错误恢复是闭环的一部分。** 工具失败不会中断循环，而是作为 `role="tool"` 的观察消息写回 history；模型在下一轮能看到「文件不存在」并换一种做法。`tests/test_model_agent.py` 的 `test_scripted_model_recovers_from_tool_error` 专门验证了这条路径。

**多工具调用要逐个配对。** 模型一轮可能返回多个 `tool_calls`，每个都必须执行，并且各用自己原始的 `tool_call_id` 写回一条 `tool` 消息，否则接口会报配对错误。

## 为什么用 `for ... else`

Python 的 `for ... else` 在循环**没有被 `break` 提前退出**时执行 `else` 分支，正好对应「轮数耗尽仍未给出最终回答」的情况，比额外维护一个标志位更清晰。

## 动手实验

给主循环加一个「重复调用检测」：如果最近两轮的工具名与参数完全相同，就主动注入一条观察「你在重复同一个操作，请换一种方式或结束」，防止模型陷入死循环。
