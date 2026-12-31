# M29 单条知识和经验演进

## 适用范围

开发目录和已初始化的独立工作区支持 GKD 的八项演进操作。原项目只有 v0，139 份初始正文与当前原库逐份相同，版本记录含 63 条来源摘要，没有历史候选和回滚记录。独立工作区携带初始版本索引，正文复用已核对的 GKD 输入。历史来源摘要与当前登记的差异可用 `evolution stale` 检查。本次原库过期数为 0。

## 提案

在工作区外或本地临时目录准备 JSON。以下样例仅说明格式。应当填写实际来源、可复核证据和改动理由。

```json
{
  "kind": "experience",
  "title": "三角形公共边覆盖排查",
  "proposed_by": "提案人",
  "content": {
    "symptom": "公共边出现裂缝",
    "cause": "边界判定不一致",
    "fix": "核对相邻三角形公共边上的像素覆盖次数",
    "gkus": ["GKU-RASTER-0001"]
  },
  "source_ids": ["SRC-GAMES101-HOME"],
  "evidence": ["reports/labs/lab-01.json"],
  "rationale": "示例，实际使用前需核对证据与结论是否相符"
}
```

`kind` 还可设为 `gku`。此时需要 `target_gku_id` 和 `domain`，如 `GKU-MATH-0001` 与 `D01`。更新现有知识时 `content` 只填待修改字段，新增时需提供完整知识字段。已接管的主题使用领域修订。证据路径相对于 GKD 输入根目录，使用清单已有文件或 README.md。提案会记录文件摘要，验证、审核和晋升时重新核对。新增经验跳过旧诊断规则引用但缺失的 EXP-013、EXP-014。

## 流程

```text
python -B -m mind evolution status
python -B -m mind evolution list --status CANDIDATE
python -B -m mind evolution propose <提案文件>
python -B -m mind evolution validate <候选ID> --regression-passed --regression-suite <已执行测试名>
python -B -m mind evolution review <候选ID> --reviewer <独立审核人> --approve --comment "<审核结论>"
python -B -m mind evolution promote <候选ID> --actor <晋升人>
python -B -m mind evolution stale
python -B -m mind evolution rollback --actor <操作人> --to-version <祖先版本号>
```

`--regression-passed` 会触发关联 CPU 实验复跑，测试名仅作备注。证据须包含覆盖目标知识的 GKD 实验报告，仅有 README 或无对应实验的新增知识无法通过。审核和晋升复核运行记录与环境。实验验证基础算法，正文准确性仍需独立审核。缺少通过声明时进入 NEEDS_REVIEW，重复内容或高度相似的标题进入 DUPLICATE。拒绝用 `--reject`。操作者为本地声明，未接入身份认证。提案人不得自审或自行晋升。

事件保存在 `knowledge/evolution/`，按内容哈希和前序摘要串联。晋升时叠加已批准正文并重建索引。原库不写入，回滚只切换到祖先版本，之后的新晋升使用新编号。历史 PROMOTED 记录保留，当前生效版本以 status 为准。只读 Skill 仅获取已建库内容。

## 验证

临时开发副本完成知识修订、经验新增、查回新正文、拒绝未审晋升、拒绝自审与自行晋升、回到 v0 及原文复原。生产目录未提交演进提案，未代签任何领域审核。
