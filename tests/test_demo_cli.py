"""离线演示与命令行入口测试。"""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from glassagent.cli import main
from glassagent.demo import DEMO_GOAL, DEMO_TEST_COMMAND, SAMPLE_PROJECT, demo_script, run_demo


class TestDemo(unittest.TestCase):
    def test_demo_end_to_end_and_repeatable(self):
        for _ in range(2):
            result, workspace, owned = run_demo()
            try:
                self.assertTrue(owned)
                self.assertEqual(result.turns, 7)
                self.assertEqual(result.tool_calls, 6)
                self.assertIn("全部通过", result.answer)
                self.assertNotIn("[工具错误]", result.ledger.replay())
                self.assertNotIn("[工具执行失败]", result.ledger.replay())
                calc = (workspace / "calculator.py").read_text(encoding="utf-8")
                self.assertIn("if not numbers:", calc)
                self.assertIn("return 0.0", calc)
                tests = (workspace / "test_calculator.py").read_text(encoding="utf-8")
                self.assertIn("test_average_of_empty_list", tests)
            finally:
                import shutil
                shutil.rmtree(workspace, ignore_errors=True)

        # 原示例工程没有被演示修改
        self.assertNotIn("if not numbers:", (SAMPLE_PROJECT / "calculator.py").read_text(encoding="utf-8"))

    def test_demo_command_matches_host_platform(self):
        # Windows 安装包只提供 python.exe，python3 会指向微软商店占位程序
        expected = "python -m unittest discover -v" if sys.platform == "win32" else "python3 -m unittest discover -v"
        self.assertEqual(DEMO_TEST_COMMAND, expected)
        with mock.patch("os.name", "nt"):
            win_script = demo_script()
        self.assertEqual(win_script[-2]["arguments"]["command"], "python -m unittest discover -v")
        self.assertIn("python -m unittest discover -v", win_script[-1]["answer"])

    def test_demo_with_explicit_out_and_trace(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "copy"
            trace = Path(tmp) / "trace.jsonl"
            result, workspace, owned = run_demo(out, trace_path=trace)
            self.assertFalse(owned)
            self.assertEqual(workspace, out)
            self.assertEqual(len(trace.read_text(encoding="utf-8").splitlines()), len(result.ledger.events))


class TestCLI(unittest.TestCase):
    def _run(self, argv):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            code = main(argv)
        return code, buf.getvalue()

    def test_demo_command(self):
        code, out = self._run(["demo"])
        self.assertEqual(code, 0)
        self.assertIn("GlassAgent 离线演示", out)
        self.assertIn("统计：7 轮，6 次工具调用", out)

    def test_run_with_custom_script_and_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp) / "ws"
            workspace.mkdir()
            (workspace / "hello.txt").write_text("hi", encoding="utf-8")
            script = Path(tmp) / "script.json"
            script.write_text(
                json.dumps([
                    {"tool": "read_file", "arguments": {"path": "hello.txt"}},
                    {"answer": "读到了 hi"},
                ], ensure_ascii=False),
                encoding="utf-8",
            )
            trace = Path(tmp) / "events.jsonl"
            code, out = self._run([
                "run", "读一下 hello.txt",
                "--workspace", str(workspace),
                "--script", str(script),
                "--trace", str(trace),
            ])
            self.assertEqual(code, 0)
            self.assertIn("读到了 hi", out)
            code2, out2 = self._run(["replay", str(trace)])
            self.assertEqual(code2, 0)
            self.assertIn("read_file(path='hello.txt')", out2)

    def test_run_without_key_reports_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, out = self._run(
                ["run", "做点事", "--workspace", tmp, "--api-key", ""]
            )
            self.assertEqual(code, 1)
            self.assertIn("缺少 API Key", out)

    def test_demo_out_nonempty_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "existing.txt").write_text("keep me", encoding="utf-8")
            code, out = self._run(["demo", "--out", tmp])
            self.assertEqual(code, 1)
            self.assertIn("非空", out)
            self.assertEqual((Path(tmp) / "existing.txt").read_text(), "keep me")


if __name__ == "__main__":
    unittest.main()
