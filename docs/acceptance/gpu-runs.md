# M28 桌面 GPU 基准

[实测清单](../../evidence/acceptance/gpu-acceptance.json) · 统一验收报告（本地 `reports/ACCEPTANCE.md`）

使用 NVIDIA GeForce RTX 5060、Vulkan、驱动 610.88、Python 3.14.4、wgpu 0.33.0、numpy 2.5.5。实测对象是 GIF 随附的 WGSL 程序。硬件时间戳测量 GPU pass，未测整帧耗时、带宽和功耗。结果仅适用于本次桌面环境，不代表移动端、GLSL、HLSL 或真实业务引擎表现。

## 结果

运行 `python -B -m mind benchmark run all --gpu --json`。每个场景预热 3 次，保留 20 个计时样本。表中时间单位为毫秒，MAD 是中位绝对偏差。链接指向包含所有指标和产物摘要的运行记录。

| 场景 | GPU 中位数 | MAD | GPU 与 CPU 参考的最大绝对误差 |
| --- | ---: | ---: | --- |
| [GGX](../../evidence/records/6a828cc4e317b06d0ffef822bb82a31785772e87e027c68185f07e3a53253178/gpu.jsonl#L3) | 0.007568 | 0.001440 | HDR 0.003006 |
| [色调映射](../../evidence/records/6a828cc4e317b06d0ffef822bb82a31785772e87e027c68185f07e3a53253178/gpu.jsonl#L1) | 0.006096 | 0.000368 | 15 组最大值 2.98 × 10⁻⁷ |
| [Kawase 模糊](../../evidence/records/6a828cc4e317b06d0ffef822bb82a31785772e87e027c68185f07e3a53253178/gpu.jsonl#L4) | 0.003616 | 0.000032 | 下采样 0.001961，上采样 0.003922 |
| [PCF 与 VSM](../../evidence/records/6a828cc4e317b06d0ffef822bb82a31785772e87e027c68185f07e3a53253178/gpu.jsonl#L2) | 0.013232 | 0.000768 | PCF 为 0，VSM 为 3.22 × 10⁻⁶ |
| [粒子更新](../../evidence/records/6a828cc4e317b06d0ffef822bb82a31785772e87e027c68185f07e3a53253178/gpu.jsonl#L5) | 0.009568 | 0.000128 | 位置与速度均为 7.15 × 10⁻⁷ |

粒子参考采用 numpy 向量化实现，使用 262144 个粒子和 10 个积分步。其他四项使用原 CPU 参考实现。相对历史视觉指标，五项全字段相等。计时差异不作为性能提升证据。

## 验收口径

本次采用历史误差作为回归基准，对 33 个绝对误差或 MAE 字段逐项核对。允许上限为历史值加 `max(1e-9, 历史值 × 1e-6)`，用于容纳数值舍入，不是跨设备质量标准。计时检查设备类型、硬件计时支持、正有限样本数、中位数与 MAD。比较要求场景、硬件与驱动、软件环境、脚本和着色器摘要、配置、预热及采样设置一致。

首次运行发现色调映射的逐算子误差是嵌套对象。改为分组逐值比较后全量复跑。另在临时副本中分别放大单个算子的误差和置零计时样本，均被检出。跨场景比较被拒绝。失败记录保留，不计入通过清单。

## 交付

在临时目录解压独立包并执行 `tests/verify_workspace.py --gpu`，通过 五组同条件比较（本地 `reports/gpu-recheck.json`）。每组第二个 ID 对应临时工作区的复跑，只保留比较结果。两轮视觉指标完全一致。复跑后 `workspace verify` 通过，交付清单未被覆盖。

流水线 9 项通过，旧项目资产无增删改。独立包中 5 份运行记录及其 40 个产物已逐项核对 SHA-256。默认生成报告只核对存档，不再次调用 GPU。

| 文件 | SHA-256 |
| --- | --- |
| graphics-mind-workspace.zip | `36558f5a65cee0bd07e371d390ac914c53c2ec970def93f08f32de0823825112` |
| graphics-mind.zip | `79f2b03dae5519afb0d9ce946e1bbc994eb3e5fa30503f1ed556da4edd2433c7` |
| graphics-mind-reports.zip | `12b8bfb0df375aa5a9f5fffb8f41230ee5d77f83c7a9d604d4e799c39c136245` |
