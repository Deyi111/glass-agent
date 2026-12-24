"""内置离线演示：无需 API Key、无需联网，真实执行「读 → 改 → 测」。

每次演示都会把 examples/sample_project 复制到独立副本中操作，
因此原示例永远干净，你可以反复运行无数次。
"""

from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path
from typing import Any

from .agent import Agent, AgentConfig, AgentResult
from .model import ScriptedModel
from .sandbox import WorkspaceFence
from .schema import ToolError
from .trace import EventLedger

SAMPLE_PROJECT = Path(__file__).resolve().parent.parent / "examples" / "sample_project"

DEMO_GOAL = "修复 calculator.py 中 average([]) 的除零崩溃，并补充对应的单元测试，最后运行测试验证。"

def _host_python_cmd() -> str:
    """按宿主平台选择命令：Windows 只提供 python.exe，python3 会命中商店占位程序。"""
    return "python" if os.name == "nt" else "python3"


PYTHON_CMD = _host_python_cmd()
DEMO_TEST_COMMAND = f"{PYTHON_CMD} -m unittest discover -v"

OLD_AVERAGE = '''def average(numbers):
    """返回列表平均值；空列表时会触发 ZeroDivisionError（待修复）。"""
    return sum(numbers) / len(numbers)'''

NEW_AVERAGE = '''def average(numbers):
    """返回列表平均值；空列表时返回 0.0。"""
    if not numbers:
        return 0.0
    return sum(numbers) / len(numbers)'''

OLD_IMPORT = "from calculator import add"
NEW_IMPORT = "from calculator import add, average"

OLD_TEST = '''    def test_add(self):
        self.assertEqual(add(2, 3), 5)'''

NEW_TEST = '''    def test_add(self):
        self.assertEqual(add(2, 3), 5)

    def test_average_of_empty_list(self):
        self.assertEqual(average([]), 0.0)

    def test_average_of_numbers(self):
        self.assertEqual(average([2, 4, 6]), 4.0)'''


def demo_script() -> list[dict[str, Any]]:
    """返回离线演示剧本：每一步都对应真实的一次工具调用。"""
    test_command = f"{_host_python_cmd()} -m unittest discover -v"
    return [
        {
            "note": "先看看工作区里有哪些文件。",
            "tool": "list_files",
            "arguments": {"path": "."},
        },
        {
            "note": "读一下 calculator.py，定位 average 的实现。",
            "tool": "read_file",
            "arguments": {"path": "calculator.py"},
        },
        {
            "note": "找到除零位置了，做最小改动：空列表直接返回 0.0。",
            "tool": "edit_file",
            "arguments": {
                "path": "calculator.py",
                "old_text": OLD_AVERAGE,
                "new_text": NEW_AVERAGE,
            },
        },
        {
            "note": "测试文件需要导入 average。",
            "tool": "edit_file",
            "arguments": {
                "path": "test_calculator.py",
                "old_text": OLD_IMPORT,
                "new_text": NEW_IMPORT,
            },
        },
        {
            "note": "补上空列表与正常列表两个测试用例。",
            "tool": "edit_file",
            "arguments": {
                "path": "test_calculator.py",
                "old_text": OLD_TEST,
                "new_text": NEW_TEST,
            },
        },
        {
            "note": "运行单元测试，验证修复是否真的生效。",
            "tool": "run_command",
            "arguments": {"command": test_command},
        },
        {
            "answer": (
                "已完成修复并验证通过：\n"
                "1. calculator.py 的 average([]) 现在返回 0.0，不再抛出 ZeroDivisionError；\n"
                "2. test_calculator.py 新增了空列表与常规平均值两个测试；\n"
                f"3. 通过 {test_command} 运行了 3 个测试，全部通过。"
            ),
        },
    ]


def prepare_demo_workspace(destination: str | Path | None = None) -> tuple[Path, bool]:
    """复制示例工程到独立目录；返回 (目录, 是否为自动创建的临时目录)。"""
    if not SAMPLE_PROJECT.is_dir():
        raise ToolError(f"找不到示例工程：{SAMPLE_PROJECT}")
    if destination is None:
        dest = Path(tempfile.mkdtemp(prefix="glass-demo-"))
        owned = True
    else:
        dest = Path(destination).expanduser().resolve()
        if dest.exists() and any(dest.iterdir()):
            raise ToolError(f"目标目录非空，为避免覆盖已有文件已拒绝：{dest}")
        dest.mkdir(parents=True, exist_ok=True)
        owned = False
    shutil.copytree(SAMPLE_PROJECT, dest, dirs_exist_ok=True)
    return dest, owned


def run_demo(
    destination: str | Path | None = None,
    *,
    trace_path: str | Path | None = None,
) -> tuple[AgentResult, Path, bool]:
    """运行一次完整演示，返回 (结果, 工作目录, 是否临时目录)。"""
    workspace, owned = prepare_demo_workspace(destination)
    fence = WorkspaceFence(workspace)
    model = ScriptedModel(demo_script(), refuse_false_success=True)
    ledger = EventLedger()
    agent = Agent(fence, model, AgentConfig(max_turns=10, max_tool_calls=20), ledger)
    result = agent.run(DEMO_GOAL)
    if trace_path:
        ledger.save_jsonl(trace_path)
    return result, workspace, owned
