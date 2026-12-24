# 第 2 章：边界守卫（Workspace Fence）

> 对应源码：`glassagent/sandbox.py`（228 行）

## 要解决什么问题

一旦允许模型执行 `edit_file` 和 `run_command`，就出现了一个非常现实的问题：**它能不能改到 `/etc/passwd`？能不能执行 `rm -rf`？**

生产环境会用容器、虚拟机、独立凭证来做隔离。教学项目要做的是把「最小防护」讲清楚，让人看懂每一道门挡住了什么、又挡不住什么。

## 路径守卫的四步

`WorkspaceFence.resolve(relative_path, allow_root=False)`：

1. 路径不能为空；
2. 拒绝绝对路径（`/etc/passwd` 直接挡掉）；
3. `(self.root / candidate).resolve()` 会展开 `..` **并跟随符号链接**；
4. 用 `os.path.commonpath([root, target]) == root` 判断结果是否仍在根内。

第 3 步的 `.resolve()` 是关键：如果有人在工作区里放一个指向外部的软链 `link.txt -> /tmp/secret.txt`，单纯字符串拼接是看不出越界的，必须解析真实路径才能发现。`tests/test_sandbox.py` 里专门用 `os.symlink` 测了这一条。

## 一个我们真的踩过的坑

`allow_root` 这个参数是调试时补上的。最早的版本统一拒绝 `target == self.root`，结果演示中第一步 `list_files(path=".")` 就报了「路径越出工作区」——因为 `.` 解析后恰好等于根目录本身。

修正方式是区分两类操作：

- `list_files`、`grep_text` 这类**目录/搜索**操作，允许指向根，传 `allow_root=True`；
- `read_file`、`edit_file`、`write_file` 这类**文件**操作，禁止把根目录当成文件，保持 `allow_root=False`。

这个坑很适合写进文章里：安全边界不是越严越好，而是要与操作语义一致。

## 原子写入与差异预览

`atomic_write()` 不直接覆盖目标文件，而是先在**同目录**创建 `.glass-` 开头的临时文件，写完再 `os.replace` 原子替换，最后在 `finally` 里清理残留临时文件。好处是进程中途失败也不会留下半截文件。

**又一个真踩过的坑**：最早用 `tempfile.mkstemp()` 创建临时文件，Linux/macOS 上一切正常，到了 Windows 上三次 `edit_file` 全部报 `PermissionError: [WinError 5] 拒绝访问`。原因是 Windows 下 `mkstemp` 会给文件加上 `O_TEMPORARY`（关闭句柄后自动删除）标志，而带这个标志的文件不允许被 `os.replace` 重命名。改成用 `secrets.token_hex()` 自己生成文件名、以独占模式 `'x'` 创建后，跨平台都稳定了。这个坑也提醒我们：**「标准库就一定跨平台」是错觉，文件替换这类操作必须在目标系统上真跑一遍。**

`make_diff()` 用标准库 `difflib.unified_diff` 生成 `--- a/xxx / +++ b/xxx` 格式的差异；`edit_file` 要求 `old_text` 在文件中**恰好出现一次**，出现 0 次或多次都拒绝修改——这是防止模型「手滑改错地方」的朴素但有效的办法。

## 命令白名单

`run_command` 有三道门：

- 首词必须在 `ALLOWED_COMMANDS`（`python3`、`python`、`pytest`、`ls`、`find`、`echo`）；
- 命令中不得出现 `; && || | > < $`、反引号、换行，防止拼接与重定向；
- 参数中不得出现 `..`，且 `cwd` 锁死在工作区，`timeout=15` 秒。

**必须讲清楚的局限**：白名单不是安全沙箱。比如 `python3 -c` 本身就能执行任意代码。真正面对不可信输入时，请上容器或虚拟机。把这句话写进 README，比装作已经绝对安全更诚实。

## 动手实验

给 `edit_file` 和 `write_file` 加一个 `confirm: bool = False` 参数：当 `confirm=True` 时只返回 diff、不真正写盘，让模型先「请示」再动手。这也是本仓库欢迎的第一个 PR 方向。
