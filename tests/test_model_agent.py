"""模型后端与 Agent 主循环测试。"""

import json
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from glassagent.agent import Agent, AgentConfig
from glassagent.model import OpenAIChatModel, ScriptedModel
from glassagent.sandbox import WorkspaceFence


class FailingModel:
    def complete(self, messages, tools):
        raise RuntimeError("模拟网络中断")


class MultiToolModel:
    def __init__(self):
        self.calls = 0

    def complete(self, messages, tools):
        self.calls += 1
        if self.calls == 1:
            return type("R", (), {
                "content": "同时读两个文件",
                "tool_calls": [
                    {
                        "id": "m1",
                        "type": "function",
                        "function": {"name": "list_files", "arguments": "{}"},
                    },
                    {
                        "id": "m2",
                        "type": "function",
                        "function": {"name": "grep_text", "arguments": '{"query": "x"}'},
                    },
                ],
                "finish_reason": "tool_calls",
            })()
        return type("R", (), {
            "content": "都看完了",
            "tool_calls": [],
            "finish_reason": "stop",
        })()


class LoopForeverModel:
    def complete(self, messages, tools):
        return type("R", (), {
            "content": "",
            "tool_calls": [{
                "id": "loop",
                "type": "function",
                "function": {"name": "list_files", "arguments": "{}"},
            }],
            "finish_reason": "tool_calls",
        })()


class TestOpenAIChatModel(unittest.TestCase):
    def test_missing_api_key(self):
        model = OpenAIChatModel(api_key="")
        with self.assertRaises(RuntimeError):
            model.complete([], [])

    def test_http_call_and_tool_calls_parsing(self):
        captured = {}

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers["Content-Length"])
                captured["body"] = json.loads(self.rfile.read(length).decode("utf-8"))
                captured["auth"] = self.headers.get("Authorization")
                payload = {
                    "choices": [{
                        "message": {
                            "content": "先列目录",
                            "tool_calls": [{
                                "id": "c1",
                                "type": "function",
                                "function": {"name": "list_files", "arguments": "{}"},
                            }],
                        },
                        "finish_reason": "tool_calls",
                    }]
                }
                body = json.dumps(payload).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                return

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            url = f"http://127.0.0.1:{server.server_port}/v1"
            model = OpenAIChatModel(api_key="test-key", base_url=url, model="demo-model")
            resp = model.complete([{"role": "user", "content": "hi"}], [{"type": "function"}])
            self.assertEqual(resp.content, "先列目录")
            self.assertEqual(resp.tool_calls[0]["function"]["name"], "list_files")
            self.assertEqual(captured["auth"], "Bearer test-key")
            self.assertEqual(captured["body"]["model"], "demo-model")
            self.assertEqual(captured["body"]["tool_choice"], "auto")
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)


class TestAgentLoop(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "a.txt").write_text("hello x", encoding="utf-8")
        self.fence = WorkspaceFence(self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def test_multi_tool_calls_in_one_turn(self):
        agent = Agent(self.fence, MultiToolModel())
        result = agent.run("看看目录和 x")
        self.assertEqual(result.answer, "都看完了")
        self.assertEqual(result.tool_calls, 2)
        self.assertEqual(result.turns, 2)
        tool_msgs = [m for m in result.history if m["role"] == "tool"]
        self.assertEqual([m["tool_call_id"] for m in tool_msgs], ["m1", "m2"])

    def test_model_failure_is_recorded(self):
        agent = Agent(self.fence, FailingModel())
        result = agent.run("目标")
        self.assertIn("模型调用失败", result.answer)
        self.assertEqual(result.ledger.events[-1].kind, "error")

    def test_budget_limits(self):
        agent = Agent(self.fence, LoopForeverModel(), AgentConfig(max_turns=3, max_tool_calls=2))
        result = agent.run("无限循环")
        self.assertEqual(result.turns, 3)
        self.assertEqual(result.tool_calls, 2)
        self.assertIn("最大工具调用次数", result.answer)

    def test_scripted_model_recovers_from_tool_error(self):
        script = [
            {"tool": "read_file", "arguments": {"path": "missing.txt"}, "note": "先试读"},
            {"answer": "哦，文件不存在，我改用列目录确认", "note": ""},
        ]
        agent = Agent(self.fence, ScriptedModel(script))
        result = agent.run("找文件")
        self.assertIn("工具错误", result.history[1]["content"])
        self.assertEqual(result.answer, "哦，文件不存在，我改用列目录确认")
        self.assertEqual(result.tool_calls, 1)

    def test_strict_scripted_model_refuses_false_success(self):
        script = [
            {"tool": "read_file", "arguments": {"path": "missing.txt"}, "note": "先试读"},
            {"answer": "已完成修复并验证通过", "note": ""},
        ]
        agent = Agent(self.fence, ScriptedModel(script, refuse_false_success=True))
        result = agent.run("找文件")
        self.assertIn("演示未完成", result.answer)
        self.assertIn("不能宣称修复成功", result.answer)
        self.assertIn("文件不存在", result.answer)
        self.assertNotIn("已完成修复并验证通过", result.answer)


if __name__ == "__main__":
    unittest.main()
