"""上下文装配器与事件账本测试。"""

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from glassagent.context import ContextAssembler
from glassagent.sandbox import WorkspaceFence, build_tools
from glassagent.trace import EventLedger


class TestContextAssembler(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "app.py").write_text("x = 1\n", encoding="utf-8")
        self.fence = WorkspaceFence(self.root)
        self.registry = build_tools(self.fence)
        self.assembler = ContextAssembler(
            self.fence, self.registry, max_history=4, max_observation_chars=30
        )

    def tearDown(self):
        self.tmp.cleanup()

    def test_system_prompt_includes_workspace_and_tools(self):
        prompt = self.assembler.system_prompt("修复 bug", max_turns=8)
        self.assertIn("修复 bug", prompt)
        self.assertIn("app.py", prompt)
        self.assertIn("edit_file", prompt)
        self.assertIn("最大轮数预算：8", prompt)

    def test_build_messages_with_empty_history(self):
        messages = self.assembler.build_messages("任务", [], max_turns=5)
        self.assertEqual([m["role"] for m in messages], ["system", "user"])
        self.assertEqual(messages[1]["content"], "任务")

    def test_trim_history_keeps_tool_pair_and_truncates(self):
        history = [
            {"role": "user", "content": "目标"},
            {"role": "assistant", "content": "", "tool_calls": [{"id": "c1"}]},
            {"role": "tool", "tool_call_id": "c1", "content": "X" * 200},
            {"role": "assistant", "content": "再调用"},
            {"role": "assistant", "content": "", "tool_calls": [{"id": "c2"}]},
            {"role": "tool", "tool_call_id": "c2", "content": "short"},
        ]
        messages = self.assembler.build_messages("目标", history)
        self.assertEqual(messages[0]["role"], "system")
        self.assertEqual(messages[1]["role"], "system")
        self.assertIn("上下文裁剪", messages[1]["content"])
        # 裁剪后的第一条历史不应是孤立的 tool 消息
        self.assertNotEqual(messages[2]["role"], "tool")
        for msg in messages:
            if msg["role"] == "tool":
                self.assertLessEqual(len(msg["content"]), 30 + 30)

    def test_no_trim_when_short(self):
        history = [{"role": "user", "content": "hi"}]
        messages = self.assembler.build_messages("目标", history)
        self.assertEqual([m["role"] for m in messages], ["system", "user"])


class TestEventLedger(unittest.TestCase):
    def test_record_replay_and_jsonl_roundtrip(self):
        ledger = EventLedger()
        ledger.record(1, "turn_start", "第 1 轮")
        ledger.record(1, "tool_call", "read_file(path='a.py')", name="read_file")
        replay = ledger.replay()
        self.assertIn("TURN_START", replay)
        self.assertIn("read_file", replay)

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sub" / "trace.jsonl"
            ledger.save_jsonl(path)
            lines = path.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 2)
            self.assertEqual(json.loads(lines[1])["data"]["name"], "read_file")
            restored = EventLedger.load_jsonl(path)
            self.assertEqual(restored.replay(), replay)


if __name__ == "__main__":
    unittest.main()
