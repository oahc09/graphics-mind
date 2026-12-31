# M11–M12 CPU 实验与基准复跑

> 本页保留历史阶段的执行记录。修订后版本及本轮复验见[综合验收](final-acceptance.md)。

本轮实际执行 70 个实验和 40 个 CPU 基准。按运行 ID 归档并复核文件，不改源项目。最终汇总见 [验收清单](../../evidence/acceptance/cpu-acceptance.json)，包含每次选用的记录路径、SHA-256、对照差异与阻塞项。

| 任务 | 实际结果 | 判定依据 |
|---|---|---|
| GIF 50 个实验 | 50 个通过 | 原运行器状态、检查项与指标 |
| GKD 20 个实验 | 20 个 CPU 部分通过 | 原报告 ok 与指标。LAB-16 的 GPU 计算及 LAB-20 的真机性能仍阻塞 |
| GKD 10 个基准 | 10 个正确性检查通过 | 原运行器 correctness_ok 为真，采样有效 |
| GIF 30 个基准 | 30 个完成测量 | 有计时、参考图、实际图、差异图和画质指标。运行器未提供统一画质通过阈值 |
| 历史 GPU 记录 | 5 个，未复跑 | 不作为本轮通过证据 |

## 实验复核

首轮记录（本地 `reports/cpu-lab.json`） 中 LAB-020 归档失败。该实验还会输出渲染计划 JSON，原归档器只接受 PNG。修正后复跑 LAB-020，同时重跑 LAB-16 与 LAB-20 保存原有 GPU 阻塞信息，见 复核记录（本地 `reports/cpu-recheck.json`）。

70 个实验的 179 个 PNG 与历史哈希一致。LAB-020 的计划文件字段顺序变化，解析后 JSON 相等，归入 formatting_only。旧报告中的 180 个引用实际为 179 张图和 1 份计划文件。所有实验的 checks 一致。LAB-010、LAB-04、LAB-16、LAB-20 的部分计时值变化，已保留差异。没有把重复运行耗时当作优化结论。

## 基准复核

批量测量（本地 `reports/cpu-benchmark.json`） 共归档 121 个 PNG。抽查 BM-02 的参考、实际、差异三张图，差异集中在阴影边缘。BM-02 和 shadow_pcf 各做两次同场景对照，输出指标相同。shadow_pcf 的可见度总和为 600/600，样本区分能力有限，不能据此认定半影质量。

```text
python -B -m mind lab compare 5cffd088f2e6481983adc2caf11c2358
python -B -m mind benchmark compare 0b9c1d9b57d04b62935bf2a904f20dbb 01b98b2572974063b73699c97e653a1c
python -B -m mind benchmark compare b529c76b4ba349c08a064a38652c80db 8ec1ac9e328948a982f844742b41de91
python -B -m unittest discover -s tests -v
Ran 9 tests in 26.034s
OK
```

验证包含脱离旧目录运行、拒绝不匹配配置和禁止通过 CPU 入口调用 GPU 任务。原文件清单复查无增删改。当前未签收完整系统，后续仍需扩展领域、研究与应用能力并完成独立交付审核。
