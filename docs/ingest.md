# 补充知识和参考资料

在开发工作区根目录使用 `python -B -m mind ingest`。首次克隆先运行 `python -B -m mind workspace init`。已有工作区先运行 `python -B -m mind workspace verify`。发布前关闭仍在读取旧索引的网页服务，避免并发修改。

## 选入口

| 命令 | 录入内容 | 验证与生效范围 |
| --- | --- | --- |
| source | 登记本地可复核的来源摘录、作者、许可、定位 | 分配 GM-SRC- 编号。摘录摘要用于核对内容，原始网页不自动下载 |
| concept | 新增原生知识，记录问题、原理、推理、边界与来源 | 分配 GM-K- 编号。审核发布后进入 mind 命名空间 |
| knowledge | 新知识单元或已有知识的局部修订 | 理论定位、假设与边界，或支持的算法对照实验。已接管条目使用 [domain revise](../README.md#知识维护与审核) |
| experience | 场景、症状、复现、排除项、限制和修复 | 关联知识及 CPU 回归，不能宣称设备实测 |
| paper | 论文书目、摘要，附作者字符串 authors、整数 year | 参考资料，需人工核对原文和分发权限 |
| course | 课程简介和按顺序排列的 lectures 标题数组 | 生成课程、讲次 ID 和自测卡。关联仅到课程级 |
| experiment | 已完成运行的 run_id | 复核记录和产物摘要，发布时归档。失败运行不予接纳 |
| resource | 提案所在目录内的相对图片路径 file | PNG 或 WebP，最多 64 MiB。检查文件头，保存内容摘要并去重 |

后四类都要填写 title、summary、proposed_by、license、locator 和 gku_ids。locator 可填 HTTP(S) 网址、DOI 或已登记的来源 ID。gku_ids 关联现有 GKU。网址与 DOI 只做格式检查，不会联网下载或验证论文。发布后的资料标记为 reference，可通过知识搜索、library、图谱、网页和伴随学习访问。后续引用版本发生变化时，origin.changed_references 列出需要复核的 ID。

## 添加原生知识

新主题可以直接使用 source 和 concept。旧 GKU 的修订和需要独立数值回归的算法走 knowledge。已接管领域保留原审核流程。concept 用于有出处的解释性知识，审核人须独立核对推理和适用边界，不能借此宣称算法已通过实验。

1. 运行 `python -B -m mind ingest template source --json`。填写 title、proposed_by、summary、authors、locator、license、excerpt。locator 可以是 DOI、公开网址或已发布论文的 REF- 编号。仅录入有权保存和随包分发的摘录。
2. 运行 `python -B -m mind ingest source .local/source.json --json`，按下文的 validate、review、publish 步骤发布。使用 `python -B -m mind source verify --json` 检查来源摘要。这项检查只核对本地记录。
3. 运行 `python -B -m mind ingest template concept --json`，填写 title、proposed_by、summary、domain、question、reasoning、limitations。source_ids 至少关联一个已发布的 GM-SRC- 或有摘要的历史来源。prerequisites 填已存在的 GM-K- 或 GKU 编号，courses 填已登记课程编号。没有对应关联时使用空数组。
4. 运行 `python -B -m mind ingest concept .local/concept.json --json`，再独立审核、发布。用 `knowledge get mind:GM-K-编号`、`knowledge dependencies GM-K-编号` 和 `graph trace GM-K-编号` 核对生效内容、先修项和来源。替换示例编号后执行。
5. 撤回依赖项前，先撤回依赖它的原生知识。改动已绑定的来源会触发校验。如果操作被拒绝，先恢复原材料，再按依赖顺序修订。

## 从一条提案开始

以论文为例。下面命令生成空模板，填写并核对后再提交。PowerShell 使用无 BOM 的 UTF-8 保存。

```powershell
$proposal = (python -B -m mind ingest template paper --json | ConvertFrom-Json).template
$path = Join-Path (Get-Location) '.local/paper.json'
[IO.File]::WriteAllText($path, ($proposal | ConvertTo-Json -Depth 20), [Text.UTF8Encoding]::new($false))
```

```powershell
python -B -m mind knowledge search 光栅化 --json
python -B -m mind ingest paper .local/paper.json --json
python -B -m mind ingest list --json
python -B -m mind ingest show REF-ID --json
python -B -m mind ingest validate REF-ID --json
```

将 REF-ID 换成实际返回的编号，包括 GM-SRC- 或 GM-K-。knowledge 和 experience 返回 CAND- 开头的编号，复用原有演进历史及[验证要求](acceptance/m33.md)。修改已有知识时，content 只保留实际要修改的字段。新增知识时用完整模板。来源必须已登记并有摘要，evidence 填写包内逻辑路径。新增论文书目不会自动注册成可供正式知识引用的已验证来源。

## 可选的 AI 起草

准备不超过 48 KB 的 UTF-8 纯文本笔记。选择 codex 或 claude，先查看预览。预览包含笔记与本地检索到的材料，不发送请求。

```powershell
$preview = python -B -m mind ingest draft paper notes.md --provider codex --json | ConvertFrom-Json
$preview.preview
```

确认有权把预览内容发送给所选模型服务后再运行下一条，可能产生费用。笔记、检索内容或提供方变化后须重新预览。

```powershell
$result = python -B -m mind ingest draft paper notes.md --provider codex --confirm $preview.confirm --json | ConvertFrom-Json
$result.draft | ConvertTo-Json -Depth 20
```

结果只返回草稿。人工核实来源、许可、知识关联和实验依据，填写真实提案人，再按上节保存并提交。不要把模型生成的推理当成实验证据。

## 审核、发布与撤回

审核人查看 show 返回的提案与依据。确认通过才执行 approve，有问题时改用 reject 并说明原因。被驳回的内容修订后重新提交。审核和发布都必须由提案人以外的人员操作。姓名由操作人填写，系统不提供账户身份认证。

```powershell
python -B -m mind ingest review REF-ID --reviewer "审核人" --approve --comment "填写核对依据和适用限制"
python -B -m mind ingest publish REF-ID --actor "发布人" --comment "填写发布理由"
python -B -m mind knowledge get REF-ID --json
python -B -m mind graph trace REF-ID --json
python -B -m mind ingest release --json
```

publish 更新本地活动索引。CAND- 提案生效后按知识 ID 或经验 ID 检索。release 执行完整流水线，生成工作区与离线 Skill 包，不会提交 Git 或推送。检查 failed 和 blocked 均为 0。若流水线失败，先排查，已生效的内容不会自动撤回。撤回后重新执行 release 并重启网页服务。

```powershell
python -B -m mind ingest rollback REF-ID --actor "操作人" --comment "说明撤回原因"
```

撤回后用 `ingest list` 或 `ingest show 编号` 查看 ROLLED_BACK 状态和历史。参考资料可单条撤回，关联的派生讲次一同退出索引。知识与经验只能按最新生效顺序回退。不可直接修改已有历史。

## 冲突和恢复

- 已发布内容和在审提案都参与查重。重复标题、同一 DOI 的不同网址形式、同类资料的相同来源和正文等会被拒绝。conflicts 会提示相似标题，以及相近正文中的否定表达或数值差异。规则基于相邻字符重合度，可能误报或漏报，需要审核人比对原文，检查单位、条件和适用范围。
- 写入、打包和流水线共用工作区写锁。遇到占用提示时，待前一个操作结束再重试，不要删除锁文件。普通查询可继续读取索引快照。
- 新增、撤回会同步更新事件链与活动清单。出现历史不一致时，先从同一版本恢复事件文件和活动清单。不要通过编辑摘要或强行重建覆盖问题。恢复材料齐全后执行 workspace recover 和 workspace verify。
- 发布时校验失败会撤销本次新建的资源批次并恢复事件文件，保留审批状态以便修复后重试。突然断电或进程被强制终止时，先核对历史、归档与索引再恢复。

## 保存与交付

- 原生知识、来源和四类参考资料草稿、驳回记录和待归档图片留在本机 `.local/ingest.sqlite`。审核需使用同一开发工作区。发布后 `knowledge/intake/events.jsonl` 记录提案、证据摘要、审核决定和发布或回退事件。
- 知识和经验继续写入 `knowledge/evolution/`。审核历史按原有机制保留。领域审核走独立流程。
- 交付时核对事件、活动清单、引用的实验批次和基线是否完整。保留旧版本依赖的图片和实验。不要把个人进度、临时数据库或构建产物提交到 Git。
- 在开发目录可用 `python -B -m mind workspace build` 和 `python -B tests/verify_ingest.py` 在一次性副本中演练审核和发布。
