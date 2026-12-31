# M20 流水线和扩展验收

> 本页保留历史阶段的执行记录。修订后版本及本轮复验见[综合验收](final-acceptance.md)。

## 本地流水线

`python -B -m mind pipeline run --no-resume --json` 实际执行 7 项任务，passed 7、failed 0、blocked 0。随后默认续跑返回 skipped 7。完整任务由 `pipeline tasks` 列出。

- index 重建本地索引，audit 逐条核实正文与关系，skill 在通过审计后生成离线包。审计报告仍保留循环依赖和缺失引用，任务成功只表示核对完成。
- runtime 生成 127 项 CPU 任务。evidence 校验历史 70 个实验与 40 个基准的任务集合、原运行版本、状态、记录及产物摘要。未使用新运行器重测这 110 项。
- extension 复跑 5 个扩展实验。workspace 汇集两条分支的产物，生成本机重建包。
- SQLite 写锁限制同一工作区只能有一个流水线写入者，单任务状态原子替换。模拟来源缺失时 index 失败，其余 6 项阻塞。并发写入和未知任务名均被拒绝。
- 原 GKD 的 57 项旧仓库任务不直接运行。新流程不写入旧仓库，不调用外部模型或代替审核签字。30 个顶层入口有 10 个替代流程、20 个部分覆盖，详见 [能力对照表](../../registry/capabilities.json)。

## 扩展实验复验

下列记录均由本次流水线生成。剔除 elapsed_s 和 report 后比较完整指标，另按相对路径和 SHA-256 对照 9 张 PNG，5 项指标及图像均相符。

| 任务 | 内容 | 记录 |
|---|---|---|
| EXT-01 | 蒙特卡洛直接光照估计 | [结果](../../evidence/records/6a828cc4e317b06d0ffef822bb82a31785772e87e027c68185f07e3a53253178/extension.jsonl#L7) |
| EXT-02 | 解析辐射场体渲染 | [结果](../../evidence/records/6a828cc4e317b06d0ffef822bb82a31785772e87e027c68185f07e3a53253178/extension.jsonl#L1) |
| EXT-03 | 三维高斯投影与合成 | [结果](../../evidence/records/6a828cc4e317b06d0ffef822bb82a31785772e87e027c68185f07e3a53253178/extension.jsonl#L5) |
| EXT-04 | 地形侵蚀、L 系统与 WFC | [结果](../../evidence/records/6a828cc4e317b06d0ffef822bb82a31785772e87e027c68185f07e3a53253178/extension.jsonl#L3) |
| EXT-05 | 移动端流量、纹理、热衰减和 VRS 解析模型 | [结果](../../evidence/records/6a828cc4e317b06d0ffef822bb82a31785772e87e027c68185f07e3a53253178/extension.jsonl#L6) |

以上均为 CPU 参考结果。EXT-05 未测量物理手机。

## 独立交付

`python -B -X utf8 tests/verify_workspace.py` 通过。无同级旧项目时，重新核对 667 条知识、3,234 条关系、Web 和 CLI 结果、127 项运行任务、LAB-020、INNO-10、两种引擎方案及离线安装卸载。模拟 extension 停在 running 状态，恢复时跳过 index 和 runtime。破坏 CPU 包可重建，修改扩展输入后重跑 runtime 和 extension。独立运行器回归测试通过。

- 工作区 SHA-256 为 `6b2a7d19a5d168e6121b69e37974535335957e92d7cabca482ab9ed268a8a190`。
- Skill SHA-256 为 `3524709617c32f7a46ba841717be566373450281444b9e69f7eeba00517d6d10`。
