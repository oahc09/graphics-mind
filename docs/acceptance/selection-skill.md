# M07–M08 选型与技能验收

本轮通过本机功能验收和独立离线试用。尚未验收公开分发、真机 GPU 性能或宿主自动触发。

## M07 决策规则

索引共 3964 项。新增 GIF 8 条工程规则与 GKD 18 条选型规则。逐个用 26 个决策 ID 查询，全部命中原规则。两方的 ID 保留前导零，避免将 DEC-02 和 DEC-002 合并为同一项。

执行 `python -B -m mind recommend --task "移动端软阴影" --device mobile --api webgl2 --memory-mb 14 --json`。

- 在 GKD 的 DEC-002 中，双级联 4-tap PCF 的规则估算为 12 MB。双级联 VSSM 估算 16 MB，超出预算。1 MB 预算或不支持的 API 下没有自动推荐。
- GIF 的 DEC-02 单列深度纹理、光源类型、候选前提及实测项。工程候选未自动通过设备筛选，仍需核对。未将规则评分换算为设备耗时。

## M08 本机技能

运行 `python -B -m mind skill build`。产物为 dist/graphics-mind.zip，SHA-256 为 `f107b2f21ed9f4fa8aa1a6ba38aec2fe6f63e2b3ba378cfa7a5ffe9afd298c4b`。ZIP 与校验文件一致，内部清单列出的 17 个文件逐个匹配。数据版本为 `56176e273d761014f8058024d1fb7f88620122de82aa5ac7b5105f2a35e01ab4`。

两个技能格式检查均通过。第二个检查器使用本机已有的 PyYAML，运行核心仅需 Python 标准库和 SQLite FTS5。安装测试在临时中文路径进行，覆盖安装、同源更新、保留用户修改、卸载。没有对用户实际技能目录做安装或改动。

独立试用仅提供 ZIP 和用户场景。测试方在隔离目录执行 doctor、移动端选型、TAA 拖影诊断及三种阴影比较。结果复现 12 MB 与 16 MB 的预算筛选，TAA 命中 DIAG-008 与 FP-08，能给出运动向量和历史钳制排查步骤。未读取原项目。

```text
python -B -m unittest discover -s tests -v
test_diagnose ... ok
test_failed_rebuild_and_snapshot ... ok
test_inventory ... ok
test_offline_skill ... ok
test_recommend ... ok
test_topics ... ok
Ran 6 tests in 12.045s
OK
```

## 后续范围

离线快照用于本机查询。GKD 选型与诊断规则的分发许可仍需核实。EXP-013 和 EXP-014 两处缺失引用继续显示警告。未迁移领域的正文仍由原项目维护，下一阶段需处理分域映射、证据关联与版本回退。
