# 第 4 章：事件账本（Event Ledger）

> 对应源码：`glassagent/trace.py`（76 行）

## 要解决什么问题

Agent 跑完一轮，如果你只看到最终回答，很难回答这些问题：它到底试过几次？哪一步读错了文件？为什么突然改了策略？

「让黑盒变透明」不能只靠 README 里说得漂亮，得在数据层面留痕。

## 数据结构

每条 `Event` 有五个字段：

| 字段 | 含义 |
|---|---|
| `step` | 第几轮 |
| `kind` | 事件类型：`turn_start` / `model_response` / `tool_call` / `tool_result` / `finish` / `error` |
| `message` | 一句话人类可读描述 |
| `data` | 附加结构化数据（字典） |
| `timestamp` | UTC 时间戳（精确到秒） |

`EventLedger.record()` 追加事件，`replay()` 输出对齐的时间线，`save_jsonl()` / `load_jsonl()` 负责落盘与回放。

## 为什么选 JSONL

不用一个大的 JSON 数组，而是**每行一条 JSON**：

- 运行中可以边跑边追加，不用等结束再一次性写文件；
- 某行损坏不影响其他行；
- 可以直接用 `jq`、`grep` 或 Python 逐行分析。

试试：

```bash
python3 -m glassagent demo --trace /tmp/trace.jsonl
python3 -m glassagent replay /tmp/trace.jsonl
```

## 和 CLI 退出码的关系

`cli.py` 的 `run` 子命令会检查账本里是否存在 `kind == "error"` 的事件；一旦模型调用失败，就返回非零退出码。这样账本不只是给人看的日志，也成了程序判断运行成败的依据。

## 动手实验

给 `Event` 增加 `duration_ms` 字段，在 `Agent.run` 里记录每轮耗时，然后写个小脚本统计「模型思考」与「工具执行」各占多少时间。
