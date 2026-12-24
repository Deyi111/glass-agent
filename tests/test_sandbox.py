"""边界守卫与六个内置工具测试。"""

import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from glassagent.sandbox import ALLOWED_COMMANDS, WorkspaceFence, build_tools


class TestWorkspaceFence(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "workspace"
        self.root.mkdir()
        (self.root / "notes.txt").write_text("hello\nworld\n", encoding="utf-8")
        self.fence = WorkspaceFence(self.root)
        self.tools = build_tools(self.fence)

    def tearDown(self):
        self.tmp.cleanup()

    def test_resolve_normal_and_reject_escape(self):
        self.assertEqual(self.fence.resolve("notes.txt"), self.root / "notes.txt")
        self.assertEqual(self.fence.resolve(".", allow_root=True), self.root)
        for bad in ["..", "../outside.txt", "/etc/passwd"]:
            with self.assertRaises(Exception):
                self.fence.resolve(bad)
        with self.assertRaises(Exception):
            self.fence.resolve(".")

    def test_symlink_escape_blocked(self):
        outside = Path(self.tmp.name) / "secret.txt"
        outside.write_text("secret", encoding="utf-8")
        link = self.root / "link.txt"
        os.symlink(outside, link)
        with self.assertRaises(Exception):
            self.fence.resolve("link.txt")

    def test_list_files_and_ignore_cache(self):
        cache = self.root / "__pycache__"
        cache.mkdir()
        (cache / "a.pyc").write_bytes(b"\x00")
        out = self.tools.call("list_files", {"path": "."})
        self.assertIn("notes.txt", out)
        self.assertNotIn("__pycache__", out)

    def test_read_file_numbered_and_truncated(self):
        out = self.tools.call("read_file", {"path": "notes.txt"})
        self.assertIn("1 | hello", out)
        self.assertIn("2 | world", out)
        truncated = self.tools.call("read_file", {"path": "notes.txt", "max_chars": 5})
        self.assertIn("已截断", truncated)

    def test_grep_text(self):
        self.assertIn("notes.txt:2: world", self.tools.call("grep_text", {"query": "world"}))
        self.assertIn("未找到匹配", self.tools.call("grep_text", {"query": "不存在"}))

    def test_edit_file_diff_and_uniqueness(self):
        result = self.tools.call(
            "edit_file",
            {"path": "notes.txt", "old_text": "hello", "new_text": "hi"},
        )
        self.assertIn("已修改 notes.txt", result)
        self.assertIn("--- a/notes.txt", result)
        self.assertEqual((self.root / "notes.txt").read_text(encoding="utf-8"), "hi\nworld\n")

        # 同一段文本已不存在，应报错而不是静默成功
        self.assertIn("未找到", self.tools.call(
            "edit_file",
            {"path": "notes.txt", "old_text": "hello", "new_text": "x"},
        ))

        (self.root / "dup.txt").write_text("aa\naa\n", encoding="utf-8")
        self.assertIn("不够唯一", self.tools.call(
            "edit_file",
            {"path": "dup.txt", "old_text": "aa", "new_text": "bb"},
        ))

    def test_write_file_create_and_overwrite_labels(self):
        created = self.tools.call("write_file", {"path": "new.txt", "content": "A"})
        self.assertIn("已创建 new.txt", created)
        overwritten = self.tools.call("write_file", {"path": "new.txt", "content": "B"})
        self.assertIn("已覆盖 new.txt", overwritten)
        self.assertEqual((self.root / "new.txt").read_text(), "B")

    def test_atomic_write_replaces_without_tempfile_residue(self):
        # Windows 上 tempfile.mkstemp 的 O_TEMPORARY 标志会让 os.replace 报 WinError 5；
        # 这里连续覆盖写入，确保替换成功且不遗留 .glass- 临时文件。
        for text in ("第一版", "第二版", "第三版"):
            self.fence.atomic_write("notes.txt", text)
            self.assertEqual((self.root / "notes.txt").read_text(encoding="utf-8"), text)
        leftovers = [p.name for p in self.root.iterdir() if p.name.startswith(".glass-")]
        self.assertEqual(leftovers, [])

    def test_run_command_whitelist_and_real_execution(self):
        ok = self.tools.call("run_command", {"command": "python3 -c 'print(6 * 7)'"})
        # '-c' 中无禁止字符时应成功，且不越界
        self.assertIn("退出码：0", ok)
        self.assertIn("42", ok)

        blocked = self.tools.call("run_command", {"command": "rm -rf /"})
        self.assertIn("不在白名单", blocked)
        chained = self.tools.call("run_command", {"command": "ls && echo hacked"})
        self.assertIn("禁止字符", chained)
        traversal = self.tools.call("run_command", {"command": "python3 ../outside.py"})
        self.assertIn("禁止出现", traversal)
        self.assertIn("python3", ALLOWED_COMMANDS)


if __name__ == "__main__":
    unittest.main()
