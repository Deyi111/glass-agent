# 架构与一次运行的完整解剖

## 组件依赖

```mermaid
flowchart TB
    CLI[cli.py<br/>demo / run / replay]
    DEMO[demo.py<br/>示例工程 + 离线剧本]
    AG[agent.py<br/>主循环]
    CTX[context.py<br/>上下文装配器]
    MOD[model.py<br/>OpenAIChatModel / ScriptedModel]
    SCH[schema.py<br/>工具契约]
    SB[sandbox.py<br/>边界守卫 + 6 个工具]
    TR[trace.py<br/>事件账本]

    CLI --> AG
    CLI --> DEMO
    DEMO --> AG
    DEMO --> MOD
    AG --> CTX
    AG --> MOD
    AG --> SCH
    AG --> TR
    CTX --> SB
    CTX --> SCH
    SB --> SCH
```

依赖是单向的、无环的：`schema.py` 是最底层，`agent.py` 在最上层。读代码时按 `schema → sandbox → context → trace → model → agent` 的顺序，不会有「先有鸡还是先有蛋」的困扰。

## 一次 demo 的消息如何增长

`glass-agent demo` 中，`history` 的变化如下（每条 assistant 工具调用后面紧跟一条 tool 观察）：

| 轮次 | 发给模型的消息条数 | 模型动作 | 工具观察 |
|---|---|---|---|
| 1 | 2（system + user） | `list_files(".")` | `calculator.py`、`test_calculator.py` |
| 2 | 4 | `read_file("calculator.py")` | 带行号的源码 |
| 3 | 6 | `edit_file("calculator.py")` | unified diff |
| 4 | 8 | `edit_file("test_calculator.py")` | unified diff |
| 5 | 10 | `edit_file("test_calculator.py")` | unified diff |
| 6 | 12 | `run_command(...)` | `退出码：0`，3 个测试 OK |
| 7 | 14 | 输出最终回答 | — |

到第 7 轮时历史正好 12 条，等于 `max_history` 默认值，因此**没有触发裁剪**。把 `max_history` 设成 6 再跑一次，就能在日志里看到「上下文裁剪」的 system 提示出现，并验证 tool 消息配对依然合法。

## 几个刻意的取舍

| 取舍 | 理由 |
|---|---|
| 只用标准库 | 读者 `python3 -m glassagent demo` 直接跑，不与环境依赖搏斗 |
| 不引入 Agent 框架 | 框架会隐藏循环与协议，教学项目要把它们摊在桌面上 |
| 内置离线剧本模型 | 没有 API Key 也能完整验证，且让 32 个测试完全确定 |
| 错误转成观察文本 | 模型可自我修正，也是理解 Agent 容错机制的入口 |
| 教学用途的白名单 | 说明最小防护的做法与边界，并明确提示生产环境需要容器 |

## 适合的延伸方向

- 给工具加人工确认开关（diff 预览后等待输入 y/n）
- 加「重复调用检测」防止死循环
- 把上下文裁剪升级成摘要压缩
- 为事件账本加耗时统计与可视化
- 写第二个离线剧本：从零生成一个新模块及其测试
