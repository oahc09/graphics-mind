# M19 知识接管和能力对照

> 本页保留历史阶段的执行记录。修订后版本及本轮复验见[综合验收](final-acceptance.md)。

## 审计结果

`python -B -m mind audit --save` 将两个来源的正文、活动版本与 SQLite 逐条对照。对应 [迁移审计摘要](../../evidence/acceptance/migration-summary.json) 的索引版本为 `9bba2b05782bffdd4c3c698c808f88bddfbd3a5e77fb92f9feceb70df92c6aa0`。完整清单只在本地生成，可将 records 中的键传给 knowledge get。

- 528 条 GIF 知识与 139 条 GKD 知识共 667 条。654 条引用上游，13 条为本地候选，正式晋升 0 条。未按同名合并。
- 3,234 条关系按来源、起点、类型、终点和证据比对一致。部分端点是实验、实现或概念节点，仅登记于图谱，不能假定每个端点都有独立知识正文。
- GIF 的 REQUIRES 存在 G05 ↔ G06、P04 ↔ P14 两组循环。四个节点的 dependency_review 为 true，保留原关系，需复核先修方向。GKD 未发现 requires 循环。DIAG-020、DIAG-021 仍分别缺少 EXP-013、EXP-014。
- 许可文件按来源保留 SHA-256，仅用于溯源。本机包未获外部分发审核。

## 接管演练

临时工作区测试使用抗锯齿领域，模拟独立角色送审、批准、晋升。修改 ID 被拒绝，修改摘要生成新候选。激活后查询返回新正文，审核状态回到 candidate。直接以旧上游版本覆盖修订被拒绝，显式回退恢复上一版本的 promoted 状态。正式工作区三个领域仍为 submitted。身份为本地声明，演练不构成签收。

## 原入口对照

[能力对照表](../../registry/capabilities.json) 以来源和旧命令为键，值依次为处理状态、新入口、适用范围。开发目录的 assets 命令从旧 CLI 静态提取入口与行号，将对照结果写入 本地资产清单 `assets.json`。新增入口默认 pending。

| 来源 | 已有替代流程 | 部分覆盖 | 暂未迁移 |
|---|---:|---:|---:|
| GIF | 3 | 12 | 0 |
| GKD | 5 | 9 | 1 |

替代表示已有对应流程，不保证旧参数和输出完全等价。主要差异包括原始来源验证、算法比较范围、课程统计、着色器检索、研究计划和视觉分析。GKD 写入式流水线和断点恢复仍未迁移。旧项目文件对照新增、删除、变化均为 0。

## 验收记录

`python -B -m unittest discover -s tests -v` 返回 `Ran 11 tests in 121.373s` 和 `OK`。

`python -B -X utf8 tests/verify_workspace.py` 在无旧项目的临时目录重建 5,787 条记录，审计摘要与开发目录一致。Web 和 CLI、122 项任务装载、LAB-020、INNO-10、双工程方案、Skill 安装卸载与修改检测通过。工程方案未在真机运行。

本次本地包 SHA-256 如下。

- 工作区 `68f2853cccf8f5789455776cbdd0ddcd67706d688de6f88836070ef5ca90e148`
- Skill `0a8f3f253fa57e7004e86cf5e99358a3dfb083febb992c3ffb2358855d4150c6`
