# Graphics Mind 统一存储规范

| 用途 | 格式与位置 | 维护规则 |
| --- | --- | --- |
| 批量数据 | `knowledge/datasets/*.jsonl`、`registry/learning/lessons.jsonl`、`evidence/records/<批次>/*.jsonl` | UTF-8、LF、每行一个对象。按稳定 ID 引用，保留有教学或还原意义的行序 |
| 配置、不可变凭据 | `registry/*.json`、`web/assets.json`、`knowledge/active.json`、领域版本、审核事件、演进事件、验收清单及基线 | 活动指针和配置可按流程更新。已签署事件及版本按原始字节验证，修订时创建新版本 |
| 运行时查询 | `.local/mind.sqlite` | knowledge 视图、全文检索、关系、实验及 lessons 题库可从仓库重建。个人学习库独立保存，重建索引无法恢复个人进度 |
| 二进制资源 | `knowledge/datasets/images.zip`、`evidence/records/<批次>/images.zip` | ZIP 内以原始字节的 SHA-256 小写十六进制值命名，使用 STORE。清单保存摘要，禁止内嵌 Base64。相同字节复用已有对象 |

## 编辑与重建

按[统一摄入指南](ingest.md)维护新增资料。审核前的原生知识、来源与参考资料留在 `.local/ingest.sqlite`，发布和回退写入 `knowledge/intake/events.jsonl`。GKU 知识与经验使用原有演进事件。活动清单记录摄入事件数量和链尾摘要，普通重建拒绝历史倒退。运行时通过 .local/workspace.lock.sqlite 协调写入。

知识条目按[数据维护说明](datasets.md)编辑。题库每行包含 `id`、`group` 和 `body`，题目、评分与审核摘要一起维护。正式学习从 SQLite 按题库顺序读取，最小示例直接读取 shadows 组。修改题库后需重建索引。

图片清单使用 `encoding="sha256"`，`data` 为摘要。新增图片时先计算摘要，通过 `migration.objects.write` 将已有和新增对象写入新包，回读验证后更新清单。历史实验可以引用知识包中的对象，移除旧对象前须核对全部归档。网页路径由资源映射解析，软阴影原图另与 M37 测量凭据核对。

首次克隆运行 `python -B -m mind workspace init`。已有工作区更新后运行以下检查。

```shell
python -B -m mind index rebuild --json
python -B -m mind workspace verify --json
python -B -m mind pipeline run --json
```

## 实验归档

普通复跑保存在 `.local/runs/<run_id>/`。历史本地散件仍可从 `evidence/runs/` 读取。选定要长期保存的结果后，替换下面的 RUN_ID，可重复传入 `--run-id`。

```shell
python -B -m mind workspace archive --run-id RUN_ID --json
python -B -m mind workspace evidence --json
```

- 每次按实验种类写入完整新批次。记录行去掉换行后保留原始凭据摘要。附属 JSON 的原文和摘要写入 `artifacts.jsonl`，图片仅写新增对象。目录名是按文件名排序的文件摘要映射经 `migration.sources.packed` 编码后的 SHA-256。
- 相同运行重复归档返回 `added=0`。归档保留失败状态，不能替代审核。CPU 验收刷新、正式 GPU 清单发布及知识演进回归会归档引用的运行。历史清单中的旧路径保留用于追溯，实际查找以 `run_id` 和摘要为准。
- 提交时将新增批次、对应清单、基线和引用变更一起纳入。保留历史批次及其依赖的资源。工作区交付包包含重建材料，离线 Skill 包含只读索引与题库校验材料。
- `.local/`、`reports/`、`dist/`、历史导入副本与普通复跑均不提交。命令输出、临时状态、第三方包管理文件沿用各自协议。
