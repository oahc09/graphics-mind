# M05–M06 资产盘点与诊断验收

2026-12-26 · 本地自动化检查。保留原始记录，尚未执行独立发布审核。

## M05 文件清单

在项目根目录执行 `python -B -m mind assets --save`。输出文件 `reports/assets.json` 的版本为 `e9028f96f5111a34130f17f69762159f6cdc51a2711f8f14f9c785f76d095f52`。文件数量与索引里的逻辑记录数分开统计。

| 来源 | 文件 | 原入口顶层命令 | 映射 | 仅元数据 | 重建 | 保留历史 |
|---|---:|---:|---:|---:|---:|---:|
| GIF | 3067 | 15 | 1889 | 30 | 531 | 617 |
| GKD | 749 | 15 | 406 | 3 | 0 | 340 |

另用 pathlib 递归枚举两个来源，对照相对路径和 SHA-256，3816 项逐一相符。重复盘点没有新增、删除或变化。用小样本核对三类差异均可识别。默认排除版本控制、缓存、本机配置等非交付目录，清单的 excluded 会列出跳过的项目。

旧 CLI 经静态解析登记到各来源的 cli 字段，含原行号及对应命令。两个项目各有 15 个顶层命令，按来源分别计数。partial 只表示已接入部分功能，pending 仍待接入。未运行旧 CLI 或原项目打包工具。

GIF 有 199 条来源登记。GKD 有 63 条来源登记，和 63 条许可记录的 ID 一致，另有 52 条论文登记。外部资料只登记元数据。license_ref 指向本地核查起点，不授予分发许可。GKD 有 232 个文件尚未匹配具体许可范围，按 review 处理，离线包应排除未核实内容。

## M06 症状诊断

执行 `python -B -m mind index rebuild` 后，索引有 3938 项。GIF 的 12 条故障模式复用现有正文，GKD 新增 21 条规则与 12 条经验。逐个输入 33 个规则 ID 均能命中原规则。TAA 拖影和 shadow acne 均能返回双方建议。匹配分值仅用于排序。

| 规则 | 缺失的经验 | 当前处理 |
|---|---|---|
| DIAG-020 | EXP-013 | 三个候选原因均缺少该经验，合并显示一项警告 |
| DIAG-021 | EXP-014 | 三个候选原因均缺少该经验，合并显示一项警告 |

本节记录初始诊断结果。后续已引入[本地实验对照](../../knowledge/diagnostics/references.json)，适用范围见[独立审核记录](../../knowledge/diagnostics/review.json)。当时，两条规则保留原始关联以便追溯。诊断结果把缺失项移至 unresolved_experience，不计为可用证据。validate 返回 WARN，正式接管这两条规则前需补齐证据或经审核调整引用。

```text
python -B -m unittest discover -s tests -v
test_diagnose ... ok
test_failed_rebuild_and_snapshot ... ok
test_inventory ... ok
test_topics ... ok
Ran 4 tests in 8.188s
OK
```

下一阶段优先接入跨项目 Skill、统一选型与按领域迁移，继续保持源目录只读。
