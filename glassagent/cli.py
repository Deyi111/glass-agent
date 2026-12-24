"""命令行入口：demo / run / replay 三个子命令。"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

from .agent import Agent, AgentConfig
from .demo import DEMO_GOAL, run_demo
from .model import OpenAIChatModel, ScriptedModel
from .sandbox import WorkspaceFence
from .schema import ToolError
from .trace import EventLedger


def _cmd_demo(args: argparse.Namespace) -> int:
    result, workspace, owned = run_demo(args.out, trace_path=args.trace)
    print("=" * 68)
    print("GlassAgent 离线演示（未使用任何 API Key / 网络）")
    print("=" * 68)
    print(f"目标：{DEMO_GOAL}")
    print(f"工作副本：{workspace}")
    print("-" * 68)
    print(result.ledger.replay())
    print("-" * 68)
    print("最终回答：")
    print(result.answer)
    print("-" * 68)
    print(f"统计：{result.turns} 轮，{result.tool_calls} 次工具调用")
    if args.trace:
        print(f"事件账本已保存：{args.trace}")
    if args.keep:
        print(f"已保留工作副本：{workspace}")
    elif owned:
        shutil.rmtree(workspace, ignore_errors=True)
    return 0


def _load_script(path: str) -> list[dict]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ToolError("剧本文件顶层必须是数组")
    return data


def _cmd_run(args: argparse.Namespace) -> int:
    fence = WorkspaceFence(args.workspace)
    if args.script:
        model: OpenAIChatModel | ScriptedModel = ScriptedModel(_load_script(args.script))
    else:
        model = OpenAIChatModel(model=args.model, base_url=args.base_url, api_key=args.api_key)

    ledger = EventLedger()
    agent = Agent(
        fence,
        model,
        AgentConfig(max_turns=args.max_turns, max_tool_calls=args.max_tool_calls),
        ledger,
    )
    result = agent.run(args.goal)
    print(result.ledger.replay())
    print("-" * 68)
    print("最终回答：")
    print(result.answer)
    print(f"\n统计：{result.turns} 轮，{result.tool_calls} 次工具调用")
    if args.trace:
        ledger.save_jsonl(args.trace)
        print(f"事件账本已保存：{args.trace}")
    # 模型或接口发生故障时给出非零退出码，便于脚本与 CI 感知
    return 1 if any(event.kind == "error" for event in ledger.events) else 0


def _cmd_replay(args: argparse.Namespace) -> int:
    ledger = EventLedger.load_jsonl(args.trace)
    print(ledger.replay())
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="glass-agent",
        description="GlassAgent：一个透明、可读、从零实现的编程 Agent 教学项目",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_demo = sub.add_parser("demo", help="零配置运行内置离线演示（读代码 → 改代码 → 跑测试）")
    p_demo.add_argument("--out", help="把示例工程复制到指定空目录运行")
    p_demo.add_argument("--keep", action="store_true", help="保留自动创建的工作副本")
    p_demo.add_argument("--trace", help="把事件账本保存为 JSONL 文件")
    p_demo.set_defaults(func=_cmd_demo)

    p_run = sub.add_parser("run", help="对指定工作区执行一个目标")
    p_run.add_argument("goal", help="要让 Agent 完成的目标")
    p_run.add_argument("--workspace", default=".", help="工作区根目录（默认当前目录）")
    p_run.add_argument("--model", help="模型名，默认读取 GLASS_MODEL 或 gpt-4o-mini")
    p_run.add_argument("--base-url", help="OpenAI 兼容接口地址，默认读取 OPENAI_BASE_URL")
    p_run.add_argument("--api-key", help="API Key，默认读取 OPENAI_API_KEY")
    p_run.add_argument("--script", help="离线剧本 JSON 文件；提供后不联网、不读取 API Key")
    p_run.add_argument("--max-turns", type=int, default=10, help="最大轮数（默认 10）")
    p_run.add_argument("--max-tool-calls", type=int, default=20, help="最大工具调用次数（默认 20）")
    p_run.add_argument("--trace", help="把事件账本保存为 JSONL 文件")
    p_run.set_defaults(func=_cmd_run)

    p_replay = sub.add_parser("replay", help="回放之前保存的 JSONL 事件账本")
    p_replay.add_argument("trace", help="JSONL 账本文件路径")
    p_replay.set_defaults(func=_cmd_replay)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (ToolError, RuntimeError, OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
