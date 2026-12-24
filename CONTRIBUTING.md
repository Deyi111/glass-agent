# 参与贡献

欢迎 Issue 与 PR，尤其适合作为练手项目的小功能：

1. 给 `edit_file` / `write_file` 增加人工确认开关（先展示 diff，等待确认再写入）；
2. 在主循环里加入「连续重复调用检测」，避免模型陷入死循环；
3. 把历史裁剪升级成摘要压缩；
4. 为事件账本增加耗时统计；
5. 补充新的离线剧本 `examples/scripts/*.json` 与对应中文讲解。

## 提交前请确认

```bash
python3 -m compileall -q glassagent tests
python3 -m unittest discover -s tests -v
python3 -m glassagent demo
```

## 原则

- 保持零第三方依赖；
- 保持「一文件一概念」，代码注释用中文；
- 新增功能必须配测试；
- 不要引入对外部 Agent 项目源码的复制或改写。
