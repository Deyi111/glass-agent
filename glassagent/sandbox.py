"""概念 2：边界守卫（Workspace Fence）。

让 Agent 能改文件、能跑命令，但不越出指定的工作目录。
这里演示的是「最小可用防护」：路径归一化 + 白名单 + 超时 + 原子写入。
教学提醒：真正的生产隔离需要容器/虚拟机，白名单只是第一道门。
"""

from __future__ import annotations

import difflib
import os
import secrets
import shlex
import subprocess
from pathlib import Path

from .schema import ToolError, ToolRegistry

# 允许执行的命令首词（白名单）
ALLOWED_COMMANDS = frozenset({"python3", "python", "pytest", "ls", "find", "echo"})
# 命令中不允许出现的字符，避免管道、重定向、命令拼接与变量展开
FORBIDDEN_TOKENS = (";", "&&", "||", "|", ">", "<", "$", "`", "\n")
MAX_OUTPUT_CHARS = 8000
MAX_FILE_CHARS = 12000
COMMAND_TIMEOUT = 15

IGNORED_DIRS = frozenset({".git", "__pycache__", ".pytest_cache", ".venv", "node_modules"})


class WorkspaceFence:
    """把一切路径操作锁在同一个根目录内。"""

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root).expanduser().resolve()
        if not self.root.is_dir():
            raise ToolError(f"工作目录不存在：{self.root}")

    def resolve(self, relative_path: str, *, allow_root: bool = False) -> Path:
        """把相对路径解析为绝对路径，并拒绝任何越界尝试。

        allow_root=True 用于列目录、搜索等可以指向工作区根目录的操作；
        文件读写必须传 False，避免把根目录当成一个文件。
        """
        if not isinstance(relative_path, str) or not relative_path.strip():
            raise ToolError("路径不能为空")
        candidate = Path(relative_path)
        if candidate.is_absolute():
            raise ToolError(f"禁止使用绝对路径：{relative_path}")
        target = (self.root / candidate).resolve()
        try:
            inside = os.path.commonpath([str(self.root), str(target)]) == str(self.root)
        except ValueError:
            inside = False
        if not inside or (target == self.root and not allow_root):
            raise ToolError(f"路径越出工作区：{relative_path}")
        return target

    def make_diff(self, path: str, before: str, after: str) -> str:
        """生成统一差异格式（unified diff），供预览与教学展示。"""
        return "".join(
            difflib.unified_diff(
                before.splitlines(keepends=True),
                after.splitlines(keepends=True),
                fromfile=f"a/{path}",
                tofile=f"b/{path}",
            )
        )

    def atomic_write(self, relative_path: str, content: str) -> None:
        """先写同目录临时文件，再原子替换，避免半截文件。

        不用 tempfile.mkstemp：它在 Windows 上会给临时文件加 O_TEMPORARY
        （关闭后删除）标志，os.replace 这种文件会报 WinError 5 拒绝访问。
        改用独占创建（'x'）生成唯一文件名，跨平台都能安全替换。
        """
        target = self.resolve(relative_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        temp_name = target.parent / f".glass-{secrets.token_hex(8)}.tmp"
        try:
            with temp_name.open("x", encoding="utf-8") as handle:
                handle.write(content)
            os.replace(temp_name, target)
        finally:
            if temp_name.exists():
                temp_name.unlink()


def _truncate(text: str, limit: int = MAX_OUTPUT_CHARS) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + f"\n...[已截断，共 {len(text)} 字符]"


def _check_command(command: str) -> list[str]:
    """校验命令是否在白名单内，且不含危险拼接字符。"""
    if not isinstance(command, str) or not command.strip():
        raise ToolError("命令不能为空")
    for token in FORBIDDEN_TOKENS:
        if token in command:
            raise ToolError(f"命令包含禁止字符：{token!r}")
    try:
        parts = shlex.split(command)
    except ValueError as exc:
        raise ToolError(f"命令解析失败：{exc}") from exc
    if not parts or parts[0] not in ALLOWED_COMMANDS:
        raise ToolError(
            f"命令不在白名单中：{parts[0] if parts else ''}。"
            f"允许：{', '.join(sorted(ALLOWED_COMMANDS))}"
        )
    for part in parts[1:]:
        if ".." in part:
            raise ToolError("命令参数中禁止出现 '..'")
    return parts


def build_tools(fence: WorkspaceFence) -> ToolRegistry:
    """把工作区能力装配成一组工具，返回注册表。"""
    registry = ToolRegistry()

    @registry.register
    def list_files(path: str = ".") -> str:
        """列出工作区中某个目录下的文件与子目录。"""
        base = fence.resolve(path, allow_root=True)
        if not base.is_dir():
            raise ToolError(f"不是目录：{path}")
        lines: list[str] = []
        for entry in sorted(base.rglob("*")):
            rel = entry.relative_to(fence.root).as_posix()
            if any(part in IGNORED_DIRS for part in entry.relative_to(fence.root).parts):
                continue
            suffix = "/" if entry.is_dir() else ""
            lines.append(rel + suffix)
            if len(lines) >= 200:
                lines.append("...[文件过多，已截断]")
                break
        return "\n".join(lines) if lines else "(空目录)"

    @registry.register
    def read_file(path: str, max_chars: int = MAX_FILE_CHARS) -> str:
        """按行号读取工作区内的文本文件。"""
        target = fence.resolve(path)
        if not target.is_file():
            raise ToolError(f"文件不存在：{path}")
        try:
            content = target.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            raise ToolError(f"不是 UTF-8 文本文件：{path}") from exc
        numbered = [
            f"{idx:4d} | {line}" for idx, line in enumerate(content.splitlines(), start=1)
        ]
        body = "\n".join(numbered)
        if len(body) > max_chars:
            body = body[:max_chars] + "\n...[内容过长，已截断]"
        return body

    @registry.register
    def grep_text(query: str, path: str = ".") -> str:
        """在工作区文本文件中搜索关键词，返回匹配的文件名与行号。"""
        if not query:
            raise ToolError("搜索词不能为空")
        base = fence.resolve(path, allow_root=True)
        files = [base] if base.is_file() else sorted(base.rglob("*"))
        hits: list[str] = []
        for item in files:
            if not item.is_file() or item.suffix in {".pyc", ".png", ".jpg", ".bin"}:
                continue
            if any(part in IGNORED_DIRS for part in item.relative_to(fence.root).parts):
                continue
            try:
                for idx, line in enumerate(item.read_text(encoding="utf-8").splitlines(), 1):
                    if query in line:
                        rel = item.relative_to(fence.root).as_posix()
                        hits.append(f"{rel}:{idx}: {line}")
                        if len(hits) >= 80:
                            return _truncate("\n".join(hits) + "\n...[结果过多，已截断]")
            except UnicodeDecodeError:
                continue
        return "\n".join(hits) if hits else "未找到匹配"

    @registry.register
    def edit_file(path: str, old_text: str, new_text: str) -> str:
        """把文件中唯一出现的一段文本精确替换为另一段，并展示差异。"""
        if old_text == new_text:
            raise ToolError("old_text 与 new_text 相同，无需修改")
        target = fence.resolve(path)
        if not target.is_file():
            raise ToolError(f"文件不存在：{path}")
        before = target.read_text(encoding="utf-8")
        count = before.count(old_text)
        if count == 0:
            raise ToolError(f"未找到要替换的文本：{old_text[:80]!r}")
        if count > 1:
            raise ToolError(f"替换文本出现 {count} 次，不够唯一，请提供更多上下文")
        after = before.replace(old_text, new_text, 1)
        diff = fence.make_diff(path, before, after)
        fence.atomic_write(path, after)
        return f"已修改 {path}\n{diff}"

    @registry.register
    def write_file(path: str, content: str) -> str:
        """新建或完整覆盖工作区内的一个文本文件，并展示差异。"""
        target = fence.resolve(path)
        existed = target.exists()
        before = target.read_text(encoding="utf-8") if existed else ""
        diff = fence.make_diff(path, before, content)
        fence.atomic_write(path, content)
        action = "已覆盖" if existed else "已创建"
        return f"{action} {path}\n{diff or '(空文件)'}"

    @registry.register
    def run_command(command: str) -> str:
        """在白名单内执行一条命令，用于跑测试或查看结果。"""
        parts = _check_command(command)
        try:
            completed = subprocess.run(
                parts,
                cwd=str(fence.root),
                capture_output=True,
                text=True,
                timeout=COMMAND_TIMEOUT,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return f"[命令超时] 超过 {COMMAND_TIMEOUT} 秒：{command}"
        output = completed.stdout + completed.stderr
        return _truncate(f"退出码：{completed.returncode}\n{output.strip() or '(无输出)'}")

    return registry
