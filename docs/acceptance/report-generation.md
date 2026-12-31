# M25 双库报告生成验收

本地验收摘要（本地 `reports/ACCEPTANCE.md`） · 结构化结果（本地 `reports/acceptance.json`） · 离线文档包（本地生成 `dist/graphics-mind-reports.zip`）

## 复现

在已建库的开发目录执行 `python -B -m mind report generate --json`。独立工作区首次解压后先执行 `python -B -m mind workspace init`。完整流水线的 report 任务复用同次 audit 和 capability 的输出，核对快照版本，按日期刷新来源日志时效统计。

## 验收范围

- GIF 原命令在旧目录写文档。统一命令改为向本地压缩包写入 528 条 GIF 和 139 条 GKD 知识、12 份引擎档案、262 条来源登记和 3234 条关系的分类摘要。按来源和 ID 排序，索引链接到包内 Markdown。每页保留来源 ID、相对路径和正文各字段。
- GKD 原有 14 项验收记录完整保存在 JSON 的 `historical_gkd`，含证据路径、限制和环境阻塞。历史证据路径相对原 GKD 根目录。本次复算来源登记、覆盖率、图谱与知识对应关系、决策回放和离线能力题库。当前检查未运行 GPU、引擎、真机、外部模型或独立人工审核。
- 旧项目资产清单增删改均为零。现有 30 个入口中 26 个已有替代实现，GIF 的 knowledge、source、benchmark 和 GKD 的 evolution 仍为部分覆盖。

## 验证记录

`python -B -m mind pipeline run --json` 返回 9 项通过、0 项失败、0 项阻塞。独立工作区重建后的验收数据与开发目录迁移摘要一致。抽离历史清单构造条数错误后，生成被拒绝，已有三个输出的摘要保持不变。核对了 684 个导航及目录链接、三个压缩包摘要和历史清单全文。

| 文件 | SHA-256 |
| --- | --- |
| graphics-mind-reports.zip | `d1fcd5be49601619863fadbf7ed5c43037e1d5053b83f9e6faf983db069f1034` |
| graphics-mind-workspace.zip | `ee0cca9b065323bb23ecf98de1392b681d8febca6cad9dfc5c8e4648f244445e` |
| graphics-mind.zip | `b471a8226a2b786a89a39f79edfab3165c6ba5a887e5d6da704def0b4b0dbc90` |
