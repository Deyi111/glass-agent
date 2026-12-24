# GlassAgent · 玻璃 Agent

> **一个透明到一眼能看穿的编程 Agent。约 1200 行 Python，零第三方依赖，六个文件讲清一个 Agent 的全部工作原理。**

市面上的 AI 编程 Agent 动辄几十万行，功能很强，但读不懂。GlassAgent 反着来：它不追求替代任何产品，只追求**让你一下午读完、跑通、改得动**。

- **零门槛验证**：内置离线剧本模型，不需要 API Key、不联网，就能真实跑完「读代码 → 改代码 → 跑测试」。
- **一文件一概念**：六个核心模块，每个文件解决一个清晰的问题，注释全部为中文。
- **真实可执行**：工具调用、文件 diff、单元测试、命令白名单、JSONL 事件账本，全都是真跑的，不是示意代码。
- **完全原创**：从第一性原理设计，不基于任何现有 Agent 项目源码，仅用 Python 标准库实现。

---

## 30 秒快速开始

只需要 Python 3.10+，不用安装任何依赖。**先进入解压后的 `glass-agent` 文件夹**（能看到 `glassagent` 子目录和 `README.md` 的那一层），再运行：

```bash
python3 -m glassagent demo
```

> **Windows 用户请用 `python` 替换下面所有 `python3`**：Windows 官方安装包只提供 `python.exe`，敲 `python3` 会命中微软商店的占位程序并报 "Python was not found"。若提示 `No module named glassagent`，说明当前目录还没进到项目根目录。

你会看到 Agent 在**独立副本**里完成一套真实任务：发现 `calculator.py` 的 `average([])` 会除零崩溃 → 精确修改代码 → 补两个单元测试 → 运行 `python3 -m unittest discover -v` 并看到 3 个测试全部通过。

```
[01] TOOL_CALL      list_files(path='.')
[01] TOOL_RESULT    <- list_files：calculator.py test_calculator.py
[02] TOOL_CALL      read_file(path='calculator.py')
[03] TOOL_CALL      edit_file(path='calculator.py', ...)
[04] TOOL_CALL      edit_file(path='test_calculator.py', ...)
[05] TOOL_CALL      edit_file(path='test_calculator.py', ...)
[06] TOOL_CALL      run_command(command='python3 -m unittest discover -v')
[06] TOOL_RESULT    <- run_command：退出码：0 ... OK
[07] FINISH         任务结束，输出最终回答
```

原示例工程不会被改动，可以放心重复运行。想保留工作副本或事件账本：

```bash
python3 -m glassagent demo --out /tmp/my-demo --keep --trace /tmp/trace.jsonl
python3 -m glassagent replay /tmp/trace.jsonl
```

也可以安装成命令行工具：

```bash
pip install -e .
glass-agent demo
```

---

## 六个概念，六个文件

| # | 概念 | 源码 | 它回答什么问题 |
|---|---|---|---|
| 1 | **工具契约** Tool Contract | `glassagent/schema.py` | 怎么把普通 Python 函数变成模型看得懂的说明书？ |
| 2 | **边界守卫** Workspace Fence | `glassagent/sandbox.py` | 让 Agent 改文件时，怎么防止它越出工作区？ |
| 3 | **上下文装配器** Context Assembler | `glassagent/context.py` | 模型没有记忆，每轮该把哪些信息装进消息里？ |
| 4 | **事件账本** Event Ledger | `glassagent/trace.py` | 怎么让 Agent 的每一步都可观察、可复盘？ |
| 5 | **模型后端** Model Backend | `glassagent/model.py` | 怎么让真实大模型和离线剧本共用一套协议？ |
| 6 | **主循环** Agent Loop | `glassagent/agent.py` | 把上面五个零件拼起来，到底就是一个什么循环？ |

详细逐章讲解在 [`docs/`](docs/) 目录，建议按 01 → 06 顺序读。

### 数据流

```mermaid
flowchart LR
    G[用户目标] --> C[3 上下文装配器]
    C --> L[6 主循环]
    L --> M[5 模型后端<br/>真实 API / 离线剧本]
    M -->|tool_calls| L
    L --> S[1 工具契约]
    S --> W[2 边界守卫<br/>工作区文件与命令]
    W -->|观察结果| L
    L --> T[4 事件账本<br/>JSONL 回放]
    M -->|最终回答| A[输出]
```

**一句话总结**：Agent 不是魔法，它是一个「把工具说明书交给模型 → 执行模型点名的工具 → 把结果塞回对话」的带预算上限的循环。

---

## 接真实大模型

当你想让它处理自己的项目时，设置任意 OpenAI 兼容接口即可（DeepSeek、Qwen、Kimi、OpenAI、本地 Ollama 等）：

```bash
export OPENAI_API_KEY="你的密钥"
export OPENAI_BASE_URL="https://api.deepseek.com/v1"   # 按需替换
export GLASS_MODEL="deepseek-chat"                      # 按需替换

python3 -m glassagent run "帮我给 calculator.py 的除法加上除零保护，并补测试" \
    --workspace /path/to/your/project \
    --trace /tmp/run.jsonl
```

也可以不用环境变量，直接传 `--api-key`、`--base-url`、`--model`。

**没有 Key 也能自定义剧本**：用 `--script script.json` 传入一组工具调用，就能离线驱动 Agent 做任何演示（格式见 [`docs/05-model-backend.md`](docs/05-model-backend.md)）。

---

## 六件工具

`glassagent/sandbox.py` 提供全部内置工具，均受工作区边界约束：

| 工具 | 作用 |
|---|---|
| `list_files(path)` | 列出目录（自动忽略 `.git`、`__pycache__` 等） |
| `read_file(path)` | 带行号读取文本，超长自动截断 |
| `grep_text(query, path)` | 在文件中搜索关键词 |
| `edit_file(path, old_text, new_text)` | 精确唯一替换，返回 unified diff，原子写入 |
| `write_file(path, content)` | 新建或覆盖文件，返回 diff |
| `run_command(command)` | 白名单命令，锁定工作目录，15 秒超时 |

---

## 运行测试

```bash
python3 -m compileall -q glassagent tests
python3 -m unittest discover -s tests -v
python3 -m glassagent demo
```

共 35 个自动化测试，覆盖参数校验、路径越界与符号链接逃逸、命令白名单、历史裁剪、协议解析（含本地 HTTP 假接口）、预算上限、跨平台命令选择和 CLI 端到端流程。GitHub Actions 会在 Python 3.10 / 3.11 / 3.12 上自动执行同一套检查。

---

## 安全边界（请先读）

这是一个**教学项目**，不是生产级沙箱：

- 路径守卫能挡住 `..`、绝对路径和符号链接逃逸；
- 命令白名单 + 禁止拼接字符能挡住常见误操作；
- 但**白名单不等于真隔离**，真正不可信的环境请使用容器或虚拟机。

另外，"改代码前看 diff、改完后跑测试"是教学上的最佳实践演示，项目当前默认自动应用修改；如需人工确认，可在 `sandbox.py` 的 `edit_file` / `write_file` 中扩展交互开关，这也是很适合练手的第一个 PR。

---

## 目录结构

```
glass-agent/
├── glassagent/            # 核心代码（一文件一概念）
│   ├── schema.py          # 1 工具契约
│   ├── sandbox.py         # 2 边界守卫 + 六个工具
│   ├── context.py         # 3 上下文装配器
│   ├── trace.py           # 4 事件账本
│   ├── model.py           # 5 模型后端 + 离线剧本模型
│   ├── agent.py           # 6 主循环
│   ├── demo.py            # 内置离线演示与剧本
│   └── cli.py             # 命令行入口
├── docs/                  # 逐章中文教学 + 架构说明 + 知乎文章初稿
├── examples/sample_project/  # 带一个真实 bug 的示例工程
├── tests/                 # 35 个自动化测试
└── .github/workflows/ci.yml
```

---

## 原创与许可

本项目从零设计并独立实现，**未复用或改写任何现有 Agent 开源项目的代码**；所有概念命名、模块划分、离线剧本机制与教学文档均为本仓库原创，仅使用 Python 标准库。

采用 [MIT License](LICENSE)，可自由学习、修改与二次分发。欢迎提 Issue 与 PR，尤其是补充新的教学章节、测试用例或离线剧本。

> What I cannot create, I do not understand. —— 会造一遍，才算真懂。
