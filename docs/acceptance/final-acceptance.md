# Graphics Mind 综合验收

本页保留 2026-12-27 的验收范围。当前交付及各项变化见 [M30–M38 验收记录](m30-m38.md)。

2026-12-27 · 三个领域已通过独立 AI 审核及本地晋升，正式打包门槛通过。当前版本 `448f87983dcc38f4fd6580d470c2b574d9a19442167a398eb97fa0942ea81ce6`。

独立工作区（本地生成 `dist/graphics-mind-workspace.zip`） · 离线 Skill（本地生成 `dist/graphics-mind.zip`） · 文档包（本地生成 `dist/graphics-mind-reports.zip`） · 包摘要与审核对象（本地 `reports/package-check.json`） · [独立审核清单](domain-review.md)

## Review 修订

- 三个原提交版本保留。新版本修正 VSM 原点矩和深度差、Schlick Fresnel 符号、IBL 采样次数、TAA 重投影与 LAB-009 指标。GGX 查询区分两种 Smith 可见性实现。
- 阴影、GGX 和 TAA 着色器修订保存在版本 JSON 的 `shader_overrides`。使用 `knowledge get <主题> --json`，主题可选 VSM、GGX、TAA， 查看本地源码与上游摘要。三份片元着色器均通过 glslangValidator，阴影版本还通过 Vulkan SPIR-V 编译。下述 GPU 基准使用 WGSL，不构成这三份 GLSL 的画面实测。
- 退回内容隔离，修订派生新版本。正式打包检查使用 `python -B -m mind skill build --require-promoted`。文档包中的 `release_blockers` 单列阻塞项。
- [CPU 复跑清单](../../evidence/acceptance/cpu-acceptance.json) 绑定运行文件、执行器、环境和实验基线。清单记录复跑时的索引，之后修订的是正文和 GLSL，当前实验基线与运行依赖一致。LAB-16 和 LAB-20 的设备限制未解除。

### 第二轮独立复审

三位独立 AI 审核者分别复核了修订前后的内容，并用自己的标识完成审批与本地晋升。逐版本记录见[复审记录](domain-review.md)。

- 阴影修正了 PCSS 半影推导，区分两份 CPU 近似，限制搜索网格和 PCF 的最少采样数。
- PBR 区分高度相关 Smith 与可分离 Schlick-GGX，明确 GKD 的 A/B 系数计算范围，修复零粗糙度的数值问题。LAB-003 的 24 组比值为 0.908036–1.114892。LAB-001 的上游 VNDF 采样有偏，仅作历史复现，见[独立积分对照](ggx-reference-check.md)。
- TAA 说明了同向坐标轴下反向像素位移与正向 UV 位移的转换，并限定稳态方差公式的使用条件。
- 两条诊断规则使用经独立复核的 CPU 实验作对照。原始经验编号仍显示为上游缺失。本地未处理引用为零，未向原库补写记录。

### 运行包损坏与审批证据保护

此前已晋升版本在启动核验时会提前读取损坏的 CPU 压缩包。现在只有对照不同 JSON 文件的格式差异才会读取该包。等价复跑会同时核验新数据和原审批绑定的记录。篡改原审批凭据、替换诊断对照或改变运行依赖将使相应检查失败。

## 技术验收结果

| 项目 | 实际结果 |
| --- | --- |
| [能力对照](../../registry/capabilities.json) | GIF 15 项、GKD 15 项全部有对应实现。命令参数与历史版存在差异。已对照原项目 2,345 份输入摘要 |
| CLI 回归 | 12 项通过，包含候选、审核、晋升、回滚与失败保护。覆盖驳回后修订及演进实验复跑 |
| 流水线 | 9 项执行通过，0 失败，0 阻塞。核验此前复跑的 70 份 CPU 实验和 40 份基准记录，复跑 5 项扩展实验 |
| [迁移审计摘要](../../evidence/acceptance/migration-summary.json) | 5,881 条记录，667 条知识，3,234 条关系。1,041 条决策回放无差异 |
| [知识演进](evolution.md) | 初始 139 份 GKD 正文均匹配。隔离副本通过知识修订、经验新增、去重、证据变化、来源过期、角色隔离及回退检查 |
| [来源在线复核](online-verification.md) | 199 个地址与目录匹配。仅对其中两条联网抽验。未覆盖原登记 |
| [GPU](gpu-runs.md) | 最终独立包再次执行 5 项桌面 GPU 基准，视觉指标与开发目录相同。没有移动端性能结论 |
| 独立交付 | 无原项目目录重建 3,805 个工作区文件对应的项目，Web 与 CLI 一致。加载 127 项任务，复跑 LAB-020 和 INNO-10，验证断点恢复、产物恢复、工程适配计划、演进与回滚、Skill 安装卸载及变更检测 |
| 交付交叉检查 | 三个 ZIP 摘要正确，工作区清单 3,804 个文件、Skill 清单 48 个文件逐个匹配。从离线 SQLite 读取 667 条知识，逐条比对包内原文与迁移摘要，全部一致。13 条领域正文和 7 份复跑实验凭据匹配 |

## 复现

在开发目录执行。最后一行用专用环境做 GPU 实机复验，环境要求见 [使用说明](../../README.md)。

```powershell
python -B -X utf8 -m unittest discover -s tests -p test_pilot.py -v
python -B -m mind pipeline run --json
python -B -m mind skill build --require-promoted --json
.local/gpu-env/Scripts/python.exe -B -X utf8 tests/verify_workspace.py --gpu
```

[本轮独立工作区验证输出](standalone-check.txt) 记录独立工作区复验结果。自动生成的验收报告（本地 `reports/ACCEPTANCE.md`） 中的 GKD 历史验收状态只对应旧项目。固定模板检索前三命中 18/22，与当前原库一致，不代表外部模型测试。

## 正式验收边界

软阴影、PBR、抗锯齿均为 promoted。审核范围为本地知识、参考实现和已列证据，未代签人工验收。GKD 的 EXP-013 和 EXP-014 仍缺失，DIAG-020 和 DIAG-021 分别链接至 EXT-05、EXT-04，仅用于对照模型和固定样例。MAGE 和 CocosAirJS 仅验证工程计划生成。未做手机实测、业务引擎集成、外部模型或再分发许可验收。三个包仅限本地使用。
