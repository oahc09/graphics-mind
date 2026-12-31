# M24 问答与离线评估

当前快照 `97437163f030ae41594b3995ee1eb8861e245772313b9a0bf3065d31cc31f797`。两库 30 个旧入口中，24 项已有对应实现。GIF 的 benchmark、knowledge、report、source 和 GKD 的 evolution、report 仍为部分覆盖。

## 路由核对

使用当前 GKD 只读函数与 Graphics Mind CLI 对照以下问题。九类判断、命中顺序、证据字段及各自的诊断、选型或模式输出一致。旧入口和流程移到 `legacy`。缺失的经验记录单独标记为 `unresolved_experience`，已用 DIAG-020 验证。

| 意图 | 样例 |
| --- | --- |
| evolve | 新知识 GGX |
| migrate | 迁移 MAGE 阴影 |
| debug | TAA 拖影 |
| derive | 推导 GGX |
| implement | 实现 GGX |
| select | 推荐移动端软阴影 |
| optimize | 优化带宽 |
| compose | 液态玻璃 |
| concept | 什么是 GGX |

## 逐题结果

`python -B -m mind capability run --json` 在临时目录按当前索引恢复知识和规则。评分器和题库仅随开发工作区交付。问答路由只接收问题。流水线将评估结果写入 [capability.json](../../evidence/acceptance/capability.json)，核对路由和检索命中总数。该检查不设置质量达标线。

- 22 题、两种条件的 44 组分数与当前原库逐题相符，排除耗时。22 题的意图和前三条知识 ID 一致。
- 固定模板的平均事实覆盖率从闭卷 19.32% 增至检索辅助 92.80%。检索辅助引用精确率 100%，召回率 86.74%。未调用外部模型，不能推断真实模型、视觉或 GPU 表现。
- 前三条检索命中 18/22。未命中 B5-02、B7-01、B8-01、B8-02。GKD 历史文件 `reports/reviews/capability_benchmark.json` 记录 19/22，事实覆盖率 93.94%。B8-02 的历史有效引用含 GKU-GI-0001、GKU-GI-0004，当前缺少这两条，事实命中从 2/4 降至 1/4。保留现行评分结果，历史差异的具体版本原因尚未确定。

## 本地交付 SHA-256

- graphics-mind.zip `979e021ec61b78513a86d444ccbfff251a77d5e159cb5c4f3fcadfce082a8375`
- graphics-mind-workspace.zip `b70e65a798075010f3f0d67bb11fbbc8592054bbcc94b6b669b7d1979d766038`
