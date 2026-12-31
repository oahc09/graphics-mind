# M38 独立交付审核

2026-12-29，本地 AI 复核通过。公开示例在无完整输入的临时源码副本运行。完整工作区从交付 ZIP 解压并初始化，正式只读 Skill 在该工作区重新构建，摘要与本机交付的 Skill ZIP 一致。所有修订、损坏注入和回退都在临时副本执行，未更改开发目录中的活动指向和审核事件。

## 实测结果

| 检查 | 结果 |
|---|---|
| 公开源码示例 | 禁止联网后可独立建库、查询、比较与追溯。3 条示例记录，PCF 为 0，PCSS 为 4/7。缺少完整输入时，维护命令保留两个索引 |
| CLI、Web API、只读 Skill | GGX、IBL、PCF、PCSS、TAA、VSM 六个主题逐一核对 10 个字段，全部一致。包括全局及领域版本、审核状态、关键结论、适用条件、来源 ID 与正文 |
| 只读限制 | Skill 拒绝领域回退。候选修订激活后，完整工作区拒绝使用 `--require-promoted` 构建正式包 |
| 两次索引损坏 | 分别在原交付版和候选版覆盖临时 SQLite，执行 `workspace recover`。损坏文件均备份保留，两次恢复均回到故障前的活动版本，TAA 查询完全一致 |
| 修订后备份与双副本回退 | 在候选版上执行 `workspace build`，另解压到空目录并初始化，版本和 TAA 查询与候选版一致。两份副本分别回退，领域历史、审核状态、TAA 全部字段均与最初版本一致。原交付副本再次通过 `workspace verify` |

## 修订差异

只在 `antialiasing` 领域的 `gif:A22-TAA.summary` 末尾追加 ` [M38 temporary recovery test]`。执行 `domain diff` 确认仅该字段发生变化，映射、证据与上游均未变更。回退后标记消失，审核状态从 `candidate` 回到原来的 `promoted`。

| 对象 | SHA-256 / 版本 ID |
|---|---|
| 原工作区 ZIP | `746fcb79aa2c0c867cdec22f3e86b5f0cb75b4130c1349a79a075dfb222effcf` |
| 正式只读 Skill ZIP | `6b6c0f91a33c864b55f462a8c37f03ef19cdd3ead5d8fca6c55e01b118c8222a` |
| 原始及回退后的索引 | `448f87983dcc38f4fd6580d470c2b574d9a19442167a398eb97fa0942ea81ce6` |
| 临时候选索引 | `160fb7fffd063c8c0233d932aa9bea6749dbe773bbfff64c6a7e09f5a1514c3d` |
| 原始领域版本 | `2e8d80c661811d75e526134baecbf994072ede82a669ddf40857b8f9f1c88014` |
| 临时候选领域版本 | `30e7a4006c501800bfca1b5aeffefac7ea044680d1c30244d6b8316f4decc451` |

## 复核入口

在开发目录执行 [公开示例检查](../../tests/verify_demo.py) 和 [独立交付演练](../../tests/verify_delivery.py)。后者读取 `dist/graphics-mind-workspace.zip` 和配套摘要。两条命令均返回退出码 0。

```text
python -B tests/verify_demo.py
Offline source demo OK | PCF 0, PCSS 4/7 | missing inputs preserve both indexes
python -B tests/verify_delivery.py
M38 PASS 448f87983dcc38f4fd6580d470c2b574d9a19442167a398eb97fa0942ea81ce6
```

本次结论限于上述版本的本地交付行为。未作人工签收、外部分发许可判断、移动设备性能评估或知识内容逐条认证。
