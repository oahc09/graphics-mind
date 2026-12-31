# Graphics Mind 独立复审记录

本地快照 `448f87983dcc38f4fd6580d470c2b574d9a19442167a398eb97fa0942ea81ce6`。三个领域由不同的 AI 子 Agent 复审。提案人未执行审批。每个审核者在批准后分别执行了本地晋升。此记录不代表人工签收或外部发布。

## antialiasing

审核者 `codex-agent-taa-round2` · 状态 `promoted` · [正文与修订](../../knowledge/versions/antialiasing/2e8d80c661811d75e526134baecbf994072ede82a669ddf40857b8f9f1c88014.json)

独立 AI 复审通过。已核实当前帧邻域钳制、运动向量转换、EMA 方差前提、采样覆盖表述及 LAB-009、LAB-18 的 CPU 凭据。修订 GLSL 通过编译器检查。仅限本地知识与参考实现，不含真机画质或性能验收，无人工签名。

[submit](../../knowledge/reviews/antialiasing/2e8d80c661811d75e526134baecbf994072ede82a669ddf40857b8f9f1c88014/000001-ad61aabbd177c85f33be9b7e13a2755581b7af9bc7f6ae8787abef9d8d580bee.json) · [approve](../../knowledge/reviews/antialiasing/2e8d80c661811d75e526134baecbf994072ede82a669ddf40857b8f9f1c88014/000002-554db79d784fd9636a9966d558ba5097fcc037d7066efd84ad64652102f193cc.json) · [promote](../../knowledge/reviews/antialiasing/2e8d80c661811d75e526134baecbf994072ede82a669ddf40857b8f9f1c88014/000003-e00d6f74ff48fd68a18a16b80d2e800b4c49b84fd27713313cf1a25cc70748d8.json)

实验凭据见 [LAB-009](../../evidence/records/6a828cc4e317b06d0ffef822bb82a31785772e87e027c68185f07e3a53253178/lab.jsonl#L133)、[LAB-18](../../evidence/records/6a828cc4e317b06d0ffef822bb82a31785772e87e027c68185f07e3a53253178/lab.jsonl#L19)。

## pbr

审核者 `codex-agent-pbr-round2` · 状态 `promoted` · [正文与修订](../../knowledge/versions/pbr/ea58f7f33cee63b1ad200886a399755d131b377f1c27a49ed2e710c4afe46778.json)

独立 AI 复核，4 条正文与索引一致，三份送审实验凭据匹配。已核对 Smith 变体、Schlick 端点、IBL 范围及 LAB-003 比值。修订 GLSL 通过 glslangValidator。LAB-001 上游 VNDF 采样与 PDF 不匹配，仅作历史复现，不能作为物理能量或误差界依据。仅批准本地参考范围，不代表人工签署或画面实测。

[submit](../../knowledge/reviews/pbr/ea58f7f33cee63b1ad200886a399755d131b377f1c27a49ed2e710c4afe46778/000001-556a9fd5a73dabd56c119958f8481074ae158c986d34b907e75e609f2f16d953.json) · [approve](../../knowledge/reviews/pbr/ea58f7f33cee63b1ad200886a399755d131b377f1c27a49ed2e710c4afe46778/000002-20d33eddfa96701f4fcf2791564c40113002b322f864b091847f680ce54c1c10.json) · [promote](../../knowledge/reviews/pbr/ea58f7f33cee63b1ad200886a399755d131b377f1c27a49ed2e710c4afe46778/000003-fe5d61c94a82fe07dd3c22a2c45db26f0aa58401a772a1e00617875e7dd6de4a.json)

实验凭据见 [LAB-001](../../evidence/records/6a828cc4e317b06d0ffef822bb82a31785772e87e027c68185f07e3a53253178/lab.jsonl#L106)、[LAB-003](../../evidence/records/6a828cc4e317b06d0ffef822bb82a31785772e87e027c68185f07e3a53253178/lab.jsonl#L9)、[LAB-03](../../evidence/records/6a828cc4e317b06d0ffef822bb82a31785772e87e027c68185f07e3a53253178/lab.jsonl#L86)。

## shadows

审核者 `codex-agent-shadow-round2` · 状态 `promoted` · [正文与修订](../../knowledge/versions/shadows/bf8de864c43e7f834cd01491d94c90605ffb0eb4e7131893e1045c68d209b043.json)

独立 AI 复核 7 条正文及 3 主题实现，PCSS 两种 CPU 半影近似已区分，采样数保护和 VSM 原点矩、深度差已核实。LAB-004、LAB-05 证据一致，修订 GLSL 已通过 Vulkan 编译。仅限本地知识及参考实现，不含实机画面验收。

[submit](../../knowledge/reviews/shadows/bf8de864c43e7f834cd01491d94c90605ffb0eb4e7131893e1045c68d209b043/000001-aacc725a4b2a172d4ce93b017536a7c4417106ca33f7f8c303f2b2cbe54d7e3c.json) · [approve](../../knowledge/reviews/shadows/bf8de864c43e7f834cd01491d94c90605ffb0eb4e7131893e1045c68d209b043/000002-588a87329a75bbc17b3e43bbb317e80618cb9b9a5020cc3901cef4a3601eb678.json) · [promote](../../knowledge/reviews/shadows/bf8de864c43e7f834cd01491d94c90605ffb0eb4e7131893e1045c68d209b043/000003-743ddedc122d7b5b28c04dc06f08ec7eaae4e10fae3ee34f301f2e3446379609.json)

实验凭据见 [LAB-004](../../evidence/records/6a828cc4e317b06d0ffef822bb82a31785772e87e027c68185f07e3a53253178/lab.jsonl#L21)、[LAB-05](../../evidence/records/6a828cc4e317b06d0ffef822bb82a31785772e87e027c68185f07e3a53253178/lab.jsonl#L29)。

## 诊断对照

独立 AI 审核者另行核对了 [本地诊断对照](../../knowledge/diagnostics/references.json) 及其 [批准记录](../../knowledge/diagnostics/review.json)。原库的 EXP-013 和 EXP-014 仍缺失。DIAG-020 使用 EXT-05 的移动 GPU 分析模型，DIAG-021 使用 EXT-04 的程序化资产固定样例。查询保留 upstream_missing，未把对照样例作为原始经验或真机证据。

包校验清单（本地 `reports/package-check.json`） · [综合验收](final-acceptance.md)
