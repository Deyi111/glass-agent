# Changelog

## [0.1.0] - 2026-12-24

### Added

- 六个核心教学模块：工具契约、边界守卫、上下文装配器、事件账本、模型后端、主循环
- 六个内置工具：`list_files`、`read_file`、`grep_text`、`edit_file`、`write_file`、`run_command`
- 离线剧本模型 `ScriptedModel` 与内置演示 `glass-agent demo`（无需 API Key 与网络）
- OpenAI 兼容后端 `OpenAIChatModel`，支持通过环境变量切换模型服务
- CLI 三个子命令：`demo`、`run`、`replay`，支持 JSONL 事件账本落盘与回放
- 32 个自动化测试与 GitHub Actions（Python 3.10 / 3.11 / 3.12）
- 逐章中文教学文档 `docs/01` ~ `docs/06`、架构说明与知乎文章初稿
