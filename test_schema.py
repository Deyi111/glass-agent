"""工具契约模块测试。"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from glassagent.schema import ToolError, ToolRegistry, parse_tool_arguments


class TestToolRegistry(unittest.TestCase):
    def setUp(self):
        self.registry = ToolRegistry()

    def test_register_generates_schema(self):
        @self.registry.register
        def add(a: int, b: int = 1) -> int:
            """两数相加。"""
            return a + b

        schemas = self.registry.schemas()
        self.assertEqual(len(schemas), 1)
        func = schemas[0]["function"]
        self.assertEqual(func["name"], "add")
        self.assertEqual(func["description"], "两数相加。")
        self.assertEqual(func["parameters"]["required"], ["a"])
        self.assertEqual(func["parameters"]["properties"]["a"]["type"], "integer")
        self.assertEqual(func["parameters"]["properties"]["b"]["type"], "integer")

    def test_register_custom_name_and_description(self):
        @self.registry.register(name="grep", description="搜索文本")
        def search(query: str) -> str:
            return query

        self.assertEqual(self.registry.schemas()[0]["function"]["name"], "grep")
        self.assertEqual(self.registry.schemas()[0]["function"]["description"], "搜索文本")

    def test_duplicate_name_rejected(self):
        @self.registry.register
        def ping() -> str:
            return "pong"

        with self.assertRaises(ToolError):
            @self.registry.register
            def ping() -> str:  # noqa: F811
                return "again"

    def test_call_success_and_error_as_observation(self):
        @self.registry.register
        def boom(reason: str) -> str:
            """故意抛出错误。"""
            raise ValueError(reason)

        out = self.registry.call("boom", {"reason": "测试异常"})
        self.assertIn("[工具执行失败] ValueError: 测试异常", out)

        unknown = self.registry.call("not_exist")
        self.assertIn("[工具错误] 未知工具", unknown)

    def test_parameter_validation(self):
        @self.registry.register
        def greet(name: str) -> str:
            return f"hello {name}"

        self.assertIn("缺少必填参数", self.registry.call("greet", {}))
        self.assertIn("未声明参数", self.registry.call("greet", {"name": "a", "extra": 1}))
        self.assertEqual(self.registry.call("greet", {"name": "世界"}), "hello 世界")

    def test_varargs_rejected(self):
        with self.assertRaises(ToolError):
            @self.registry.register
            def bad(*args) -> str:
                return str(args)

    def test_parse_tool_arguments(self):
        self.assertEqual(parse_tool_arguments('{"a": 1}'), {"a": 1})
        self.assertEqual(parse_tool_arguments(""), {})
        with self.assertRaises(ToolError):
            parse_tool_arguments("{broken")
        with self.assertRaises(ToolError):
            parse_tool_arguments("[1, 2]")


if __name__ == "__main__":
    unittest.main()
