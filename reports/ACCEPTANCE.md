# Graphics Mind 本地验收

**LOCAL_CHECKS_PASSED** · 仅本地检查，人工审核、设备和外部模型另验

本地接管阻塞项 无

快照 `448f87983dcc38f4fd6580d470c2b574d9a19442167a398eb97fa0942ea81ce6`

## 当前检查

- 667 条知识，12 份引擎档案，3234 条关系。
- GIF 规则校验 528 条知识，0 项错误，0 项警告。
- 262 条来源，登记检查失败 0 项，未联网刷新。
- 决策回放 1041 例，失败 0 例。
- GKD 加权覆盖率 100.0%，仅按原库统计口径。
- 固定模板题库检索前三命中 18/22。
- 依赖环记录 0 条，未处理的经验引用 0 条。
- 领域审核 antialiasing = promoted、pbr = promoted、shadows = promoted

- DIAG-020 的上游 EXP-013 缺失。本地对照 GM-EXT-05 来自 EXT-05，运行 `5a246a54b93645d7962db195752ce08e`。CPU 分析模型。VRS 样本由 4096 减到 1792，最大像素误差约 0.691。1024² ASTC 4×4 与 8×8 占用分别为 1048576 和 262144 字节。热衰减模型从峰值 60 FPS 向 37.2 FPS 变化。不能据此判定真实手机降频或压缩画质。
- DIAG-021 的上游 EXP-014 缺失。本地对照 GM-EXT-04 来自 EXT-04，运行 `4b29fadd4ece45778adc41a33c063dc4`。CPU 固定样例。12×12 WFC 用 144 步完成，无回溯。侵蚀量和沉积量均约 47.094277。L-system 迭代 4 次生成 4096 条线段。可用于排查偏差，未复现所有故障，不能保证任意规则均有解。

## 桌面 GPU 已归档实测

生成报告时核验已有图像、误差和硬件计时记录。耗时为 GPU pass 中位数，不能用于估算移动端帧率。

| 场景 | 毫秒 | 运行 ID |
|---|---|---|
| gpu-ggx-direct | 0.007568 | `6ece8ad84359434f9b454b09ddeba776` |
| gpu-tonemap | 0.006096 | `1b352df6a2564ee58262006a5bc7e32b` |
| gpu-kawase | 0.003616 | `954e065ffcda47b2b9016483eb37633c` |
| gpu-shadow-pcf-vsm | 0.013232 | `4eb11faf5af14e36a4e131e8e8c38d55` |
| gpu-particle-update | 0.009568 | `d36ed39e99d84aa9a15c4a1a3c62f02e` |

## GKD 历史清单

原记录时间 2026-12-26T14:53:30Z，状态 ACCEPTED_WITH_ENVIRONMENT_BLOCKERS。下表保留当时结论，本次未复验其中的设备、引擎和外部模型。

| 序号 | 原验收项 | 历史状态 |
|---|---|---|
| 1 | 全部官方图形学课程盘点 100%，逐节映射完整 | PASS |
| 2 | 全部可获取知识蒸馏 100%，核心引用论文拆解完成 | PASS |
| 3 | 全部可获取正式作业、提高项、大作业完成 100% | PASS |
| 4 | 数学与第一性原理完整，核心 CPU/GPU 算法验证覆盖 100% | PASS |
| 5 | 演进、依赖、跨课程去重融合完整 | PASS |
| 6 | 算法组合、视觉知识、优化模式、失败经验均有证据 | PASS |
| 7 | 20 个标准场景可运行，正确性、视觉、性能基准完整 | PASS_WITH_ENVIRONMENT_BLOCKER |
| 8 | 已验收算法测试通过率 100%，核心索引有效率 100% | PASS |
| 9 | 决策、诊断、检索、CLI、Skill 实际可用 | PASS |
| 10 | 自动调度、断点恢复、知识进化与回滚通过测试 | PASS |
| 11 | MAGE/CocosAirJS 代表性迁移及真实 GPU 验证完成 | PARTIAL_BLOCKED_ENVIRONMENT |
| 12 | 未知任务能力评估及对照报告完成 | PASS |
| 13 | 来源可追溯率 100%，未审查第三方引入为零 | PASS |
| 14 | 独立审核完成，未关闭 P0 缺陷为零，无必要功能占位或延期 | PASS_WITH_ENVIRONMENT_BLOCKER |

详见 [验收数据](acceptance.json)。

本地文档包（本地生成 `dist/graphics-mind-reports.zip`）
