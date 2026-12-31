# Graphics Mind 首批验收记录

2026-12-26 · Windows · Python 3.14.4 · SQLite FTS5

M01–M04 本地自动化验收通过。范围为知识与图谱盘点、软阴影映射预览、查询与故障恢复。此记录不代表独立发布审核或 GPU 复测。

## 复现

在 graphics-mind 目录按顺序执行。两个来源按默认同级目录读取。

```text
python -B -m mind doctor
python -B -m mind inventory --save
python -B -m mind validate
python -B -m mind index rebuild
python -B -m mind index rebuild
python -B -m mind assist "PCSS 在我的手机上能达到多少帧？" --device mobile
python -B -m unittest discover -s tests -v
```

## 核对结果

| 任务 | 实测结果 |
|---|---|
| M01 | doctor 返回 OK，内存 FTS5 表创建成功 |
| M02 | GIF 正文 528 条，含 186 个算法目录记录，关系 2165 条。GKD 正文 139 条，关系 1069 条。另有 2 条实验、2 条 Shader 引用，共 3905 项 |
| M03 | 同一输入重建时 added、removed、changed、changed_files 均为空，mapping_changed 为 false。PCSS 和两个旧 ID 指向同一主题。LAB-004 与 LAB-05 分列，PCF 变体保留。移动端问题返回缺少目标设备实测 |
| M04 | 临时副本中模拟缺源、重复 ID、损坏 JSON，重建均非零退出。原索引字节不变，显式快照查询标注缺源。三组测试通过 |

```text
test_failed_rebuild_and_snapshot (test_pilot.Pilot.test_failed_rebuild_and_snapshot) ... ok
test_inventory (test_pilot.Pilot.test_inventory) ... ok
test_topics (test_pilot.Pilot.test_topics) ... ok
Ran 3 tests in 6.462s
OK
```

输入与映射版本为 `207761b69bd4776ce03792cfeaf2b4a3aa5e417e3f8746257e6b65e1bac0920b`。逐文件 SHA-256 可通过 inventory --json 的 inputs 查看。可重建的清单和索引仅存本机。

实施前后对正文、graph 顶层 JSON、知识注册表、试点实验与图像、两个 Shader 和 CLI 入口进行抽样集合核对。GIF 541 个文件、GKD 152 个文件前后分别一致。该检查未覆盖两个目录的全部文件。

| 来源 | 核对集合的 SHA-256 |
|---|---|
| GIF | `8229e69c5d54d94849ebfc1fa436dad03101de3caea2b7dfd5894f3f4d4614a8` |
| GKD | `96a8fa23dcde957052d2cff720802f9b59d33bc19f39ae6b945e0215c6466036` |

后续阶段仍需处理其余资产、完整诊断与技能、正式领域接管、实验执行、独立打包及审核。源项目历史实验结果仅作引用。
