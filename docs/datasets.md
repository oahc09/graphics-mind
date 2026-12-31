# Graphics Mind 数据维护

## 唯一来源

完整工作区从 `knowledge/datasets/` 中的 UTF-8 JSONL 读取材料。每行一个对象，换行使用 LF。领域修订、审批和知识演进保存在同一仓库的 `knowledge/versions/`、`knowledge/reviews/`、`knowledge/evolution/` 与 `knowledge/active.json`。建库按活动指向应用这些记录。个人学习记录、运行时数据库和离线包不参与知识编辑。

| 文件 | 维护单位 |
| --- | --- |
| concepts.jsonl | 每行一条正文。公共字段为 id、kind、title、domain、fields、origin。查询时可直接使用唯一 ID |
| relations.jsonl | 每行一条有向关系，包含 from、relation、to、source 和可选 evidence |
| annotations.jsonl | 显式关系证据，保留原顺序和说明 |
| courses.jsonl、lessons.jsonl | 每门课一行，每个讲次或作业一行。由 fields.course 关联课程，fields.gku_ids 关联知识 |
| course-layouts.jsonl | 历史清单字段顺序、课程映射和空关联的还原信息。讲次、作业、正反映射均从课程记录派生 |
| decision.jsonl、references.jsonl、registry.jsonl、graph.jsonl | 决策案例、资料、注册表、图谱节点及历史格式元数据 |
| experiments.jsonl、implementations.jsonl、images.jsonl | 复现实验、工具源码、许可原文和原始图像。图像清单保留 SHA-256，对应字节见同目录的 images.zip 和[存储规范](storage.md) |

`gif`、`gkd` 是历史命名空间，保证旧引用、审核凭据和实验输入可追溯。兼容层按需在内存中还原逻辑路径和字节，不读取旧目录，不展开到磁盘。原代码和资源许可见 [来源声明](../THIRD_PARTY_NOTICES.md)。存储迁移不改变许可范围。对外发布前仍需核对选型、诊断等材料的分发权限。

## 修改与复验

1. 先用 `python -B -m mind workspace verify --json` 核对当前工作区。首次克隆先执行 `workspace init`。不要手动修改活动清单、审核历史或凭据。
2. 已接管专题沿用 [领域修订与审核流程](../README.md)。其他参考材料按 ID 找到相应 JSONL 记录，检查关联、来源和适用范围。保留字段顺序、origin 和证据位置。先在副本修改，避免把整份 JSONL 重新排版。改动已审核依据会触发复核。
3. 例如调整某讲的教学主题时，按课程和讲次 ID 编辑 lessons.jsonl 中对应的 fields.topics。无需同步改写课程清单或讲次总表。改变知识关联时还要检查覆盖率与历史注册表。修改后关闭旧服务，串行执行下列命令。

```sh
python -B -m mind index rebuild --json
python -B -m mind workspace verify --json
python -B -m mind knowledge validate --json
python -B -m mind audit --json
python -B -m mind pipeline run --json
```

4. 查看版本、审核状态、缺失引用和回归结果。在交付内容发生变化时，独立核对迁移摘要和能力基线。离线 Skill 需要重新构建。独立包中的 workspace.json 固定交付时的摘要，校验失败时请保留原包，在开发副本处理改动。
5. 数据集解析、引用或凭据检查失败时，先修正数据并重建。仅索引损坏时使用 `python -B -m mind workspace recover`。不要将旧 SQLite 反向覆盖 JSONL。

## 运行时

本地索引位于 `.local/mind.sqlite`。统一视图 `knowledge` 暴露生效记录的 id、title、kind、domain、source、origin、body，全文检索、关联和课程仍可通过 CLI、网页和只读 Skill 访问。原始输入摘要与 JSONL 文件摘要分别用于验证历史证据和检测索引过期。显式使用 `--snapshot` 只表示读取已有快照。

旧 `knowledge/inputs/` 保持忽略。迁移后的首次克隆不需要这份副本。原机器在完成独立备份并核对后可另行处理该目录。
