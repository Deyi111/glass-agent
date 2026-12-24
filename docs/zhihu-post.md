# 知乎文章初稿（发布前请替换仓库链接并补 2 张图）

**备选标题：**
1. 我用 1200 行 Python 从零写了个「看得懂」的编程 Agent，不需要 API Key 就能跑通
2. 把 AI 编程 Agent 拆成 6 个文件之后，我终于搞清楚它到底是怎么改代码的
3. 不调框架、不接 API，从零写一个最小编程 Agent：六个模块讲完全部原理

---

## 正文

先说结论：我花了一段时间，从零写了个叫 **GlassAgent（玻璃 Agent）** 的教学项目，约 1200 行 Python，零第三方依赖，六个核心文件。它不比 Claude Code、Cursor 之类强，甚至不能算「产品」——但它能让你**一个下午读完、跑通、改得动**，而且不需要 API Key、不联网就能看到它真实地读代码、改代码、跑测试。

仓库地址：`<发布前替换为你的 GitHub 仓库链接>`

### 一、为什么又造了一个轮子

看别人几十万行的 Agent 源码，很容易产生一种错觉：「这东西太复杂了，我永远搞不懂」。但把外壳剥掉之后，Agent 的核心其实朴素得有点让人失望：

> 它就是把「工具说明书」交给模型，执行模型点名的工具，再把执行结果塞回对话，如此循环，直到模型说「做完了」。

我做这个项目的目的不是造一个更好用的助手，而是把这条链路上的每一环都拆开、写短、注释清楚，让「原来就这么回事」这件事真的发生。

### 二、先看它跑起来是什么样

```
python3 -m glassagent demo
```

不需要装任何包，只要 Python 3.10+。**Windows 用户把命令里的 `python3` 换成 `python`**（Windows 官方安装包只提供 `python.exe`），并且先进入解压后的 `glass-agent` 文件夹再运行。它会在一个独立副本里修一个真实的 bug：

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

注意这不是打印出来的假日志：`edit_file` 真的生成了 unified diff 并原子写入，`run_command` 真的起了子进程跑 `unittest`，3 个测试真的通过了。之所以不联网，是因为「决定下一步调什么」这一步由一个可替换的**离线剧本模型**提供，它和真实大模型实现同一个三字段接口。

> 【配图位 1】终端跑 `python3 -m glassagent demo` 的完整截图，最好带最后的 3 个测试 OK。

### 三、六个文件，六个问题

| 概念 | 文件 | 回答的问题 |
|---|---|---|
| 工具契约 | `schema.py` | 怎么把普通 Python 函数变成模型看得懂的 JSON 说明书？ |
| 边界守卫 | `sandbox.py` | 让 Agent 改文件时，怎么防止它越出工作区？ |
| 上下文装配器 | `context.py` | 模型没有记忆，每轮该把哪些东西重新装箱？ |
| 事件账本 | `trace.py` | 怎么让每一步都可观察、可回放？ |
| 模型后端 | `model.py` | 真实 API 与离线剧本如何共用一套协议？ |
| 主循环 | `agent.py` | 把零件拼起来，到底是个什么循环？ |

挑三个我觉得最值得讲的设计：

**1）工具说明书是自动生成的，不是手写的。** 用 `inspect.signature` 读参数名、类型注解和默认值，自动产出 JSON Schema。更关键的是 `call()` 故意不把异常抛给主循环，而是转成一段文本观察返回给模型：「文件不存在」「这段文本出现了 3 次不够唯一」。对 Agent 来说，**失败本身也是观察**，看得见错误才谈得上自我修正。

**2）路径守卫不只要防 `..`，还要防软链。** 单纯拼字符串挡不住工作区里一个指向外部的符号链接，必须 `resolve()` 展开真实路径后再用 `commonpath` 判断是否在根目录下。文件读写禁止把根目录当文件，列目录则允许 `.` 指向根。

**3）历史裁剪有个很容易踩的协议坑。** 裁剪对话历史时不能简单取最后 N 条——`role="tool"` 的消息必须紧跟在带 `tool_calls` 的 assistant 消息后面，否则接口直接 400。所以裁剪起点要向前对齐到最近一条发起工具调用的 assistant 消息。

### 四、写的过程中真踩了两个坑

一个是上面提到的 `allow_root`：最早统一拒绝「解析后等于根目录」的路径，结果演示第一步 `list_files(path=".")` 就报「路径越出工作区」。安全规则不是越严越好，得和操作语义对齐。

另一个是 CLI 退出码：模型配置错误时，异常被主循环记进了事件账本，但命令依然返回 0。对脚本和 CI 来说这是误报，后来改成检查账本里有 `error` 事件就返回非零。

把这两个坑连同修复写进测试里，比只放一段「成功输出」更让人放心。

### 五、怎么用到自己的项目里

想接真实模型，设置任意 OpenAI 兼容接口就行（DeepSeek、Qwen、Kimi、本地 Ollama 都可以）：

```bash
export OPENAI_API_KEY="你的密钥"
export OPENAI_BASE_URL="接口地址"
export GLASS_MODEL="模型名"

python3 -m glassagent run "帮我给这个项目补一个空值处理并加测试" \
    --workspace /path/to/your/project --trace /tmp/run.jsonl
```

每一步都会记进 JSONL 事件账本，可以用 `python3 -m glassagent replay /tmp/run.jsonl` 完整回放。

> 【配图位 2】`replay` 回放截图，或 `docs/architecture.md` 里的 Mermaid 架构图。

### 六、关于安全，得说句实话

路径守卫能挡住 `..`、绝对路径和符号链接逃逸，命令有白名单和超时；但**白名单不是真沙箱**，`python3 -c` 本身就能执行任意代码。教学项目的价值是把最小防护讲明白，真要面对不可信输入，请用容器或虚拟机。

代码从第一性原理独立实现，只用了 Python 标准库，MIT 协议，32 个自动化测试覆盖参数校验、越界防护、协议解析、预算限制和 CLI 全流程，CI 在 3.10 / 3.11 / 3.12 上都会跑一遍。

仓库链接再放一次：`<发布前替换为你的 GitHub 仓库链接>`

如果你也想照着做一个，建议顺序是：先跑 `demo`，再按 `docs/01` 到 `docs/06` 一章一章读源码，最后挑一个「动手实验」自己改一遍。欢迎提 Issue 和 PR，尤其是人工确认开关、重复调用检测这类小功能，很适合拿来练手。

---

## 发布前检查清单

- [ ] 把两处 `<发布前替换为你的 GitHub 仓库链接>` 换成真实仓库地址
- [ ] 补上两张截图（demo 终端输出、replay 或架构图）
- [ ] 仓库里 `README.md` 的 GitHub 链接、Topics、Description 填好
- [ ] 在 GitHub 上建仓库后，先本地 `git init && git add . && git commit`，再 `git remote add origin ... && git push -u origin main`
