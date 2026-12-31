# M26 GIF 知识校验验收

当前索引版本 `97437163f030ae41594b3995ee1eb8861e245772313b9a0bf3065d31cc31f797`。校验副本输入摘要 `d3ab8095e4251b9c86ef0aa737faf304787327c861230349bcc72a616f11f183`。

## 使用与边界

在开发目录或已初始化的独立工作区运行以下任一命令。两者复用 GIF 校验器，并提供同一份明细。

```text
python -B -m mind knowledge validate --json
python -B -m mind knowledge audit --json
```

在临时目录按原路径准备校验规则和证据，将已接管领域的当前正文放入副本。规则从受信任的本地来源加载。测试引用只通过 AST 解析定义，GPU 只核验历史测量字段。校验失败时命令返回非零，流水线的 audit 任务阻止依赖它的交付。开发目录另可通过 [迁移审计摘要](../../evidence/acceptance/migration-summary.json) 的 `gif_validation` 或 验收摘要（本地 `reports/ACCEPTANCE.md`） 查看结果。

## 核对结果

- 原库 `python -B tools/gif.py knowledge audit --json` 返回的 10 个字段与统一入口一致。528 条知识、926 个 ID、199 条来源、12 份引擎档案、50 份实验、87 条证据、2165 条关系、8 条决策、30 个基准及 12 项创新均纳入校验。错误 0，警告 0，重复标题 0。
- V1 有 347 条，V3 有 167 条，V4 有 14 条。原库条目标记 approved 不改变 Graphics Mind 的领域审核状态。抗锯齿、PBR、阴影仍为 submitted。GKD 两条经验引用缺失及 GIF 的两条依赖环仍在完整审计中列出。
- 在临时工作区将 GGX 历史测量数据替换成空对象，校验返回 1，指出 A11-GGX 的 V4 证据缺失。仅在内存中清空活动 A11-GGX 的伪代码，同样检出 `pseudocode empty`。原目录未修改。
- 完整流水线 9 项通过。独立包包含 9 个工具模块、18 份结构定义、7 份测试源码、5 份 GPU 测量记录及 HLSL 参考实现。独立包重建的完整审计与开发目录一致。只读 Skill 不含这套额外文件。
- 双库资产清单增删改为零。30 个入口中 27 个已有替代实现。剩余 GIF 来源在线验证、基准 GPU 执行及 GKD 知识演进。

## 本地交付 SHA-256

| 文件 | 摘要 |
| --- | --- |
| graphics-mind-workspace.zip | `d1328fc2e665ba3f0a42e937921294436b96da1267d73c1ef976a734c3e388f7` |
| graphics-mind.zip | `0e8c490870d463ad3abef5454d1af645d8fbd33f53b57178fd963fce61cb7340` |
| graphics-mind-reports.zip | `670c0639239176b029a13c8f5971d91636face16c64f6e4b52a1e3d808f41f96` |
