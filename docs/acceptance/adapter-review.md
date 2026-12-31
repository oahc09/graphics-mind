# M15–M16 工程方案与审核流程

## M15 工程方案

在 Graphics Mind 根目录运行以下命令。CocosAirJS 需要 Node.js 18+，本地复验使用 Node.js 24.14.0。

```powershell
python -B -m mind adapter mage --task AT-02 --memory-mb 14 --json
python -B -m mind adapter cocosairjs --task AT-02 --api webgl2 --memory-mb 14 --json
```

两条命令都按 DEC-002 返回双级联 CSM 和 4-tap PCF，估算占用 12 MB。16 MB 的 VSSM 被排除，原因见 `excluded[].excluded_reasons`。预算降至 1 MB 时两者都不返回可用方案。MAGE 和 CocosAirJS 默认分辨率分别为 1920×1080 和 1280×720，不能直接比较成本。

逐项对照（本地 `reports/adapter-parity.json`） 最初基于送审前快照。送审后在 `9bba2b05782bffdd4c3c698c808f88bddfbd3a5e77fb92f9feceb70df92c6aa0` 再次逐行核对，结果完全一致。使用 mobile、balanced、MAGE GLES3 和 CocosAirJS WebGL2，对 AT-01 至 AT-10 逐项运行当前原始 CLI。20/20 的规则和有序方案名称一致，保留的着色器引用均能定位到原文件。历史报告的方案列表有 14/20 一致，两端均在 AT-03、AT-07、AT-10 有差异，旧参数不足以确定原因。

当前只生成 EffectPlan。没有接入目标引擎或真机，`engine_executed=false`，未校准的 `estimated_ms` 为空。实际画质、峰值内存和 GPU 耗时待测。

## M16 本地审核

```powershell
python -B -m mind domain status
python -B -m mind review status shadows --json
python -B -m mind review status pbr --json
python -B -m mind review status antialiasing --json
```

三个领域均为 `submitted`，共绑定 7 份 CPU 实验证据。审核人可从 status 取得完整版本和证据，复核后执行 approve 或 reject，批准后才允许 promote。revoke 撤回晋升，domain rollback 回退候选版本。审核操作需指定 --version、--actor 和 --note。事件按领域和版本保存在 knowledge/reviews，使用上一个事件的摘要串联。操作者由本地声明，未做身份认证。提交者不能用同一身份批准或晋升自己的提案。正式数据未代签，审批和撤回只在临时副本中演练。

## 复验记录

- `python -B -m unittest discover -s tests -v` 输出 `Ran 11 tests in 132.835s` 和 `OK`。
- 独立离线检查发现 MAGE 未返回淘汰原因，以及 Skill 中实验编号路径错误。修正后通过 `python -B -m unittest discover -s tests -k offline_skill -v`，两端均检查 16 MB 候选的淘汰原因。算法比较的实验编号位于 `comparison[].members.labs`。
- Skill 结构检查返回 `Skill is valid!`。本地包 `dist/graphics-mind.zip` 的 SHA-256 为 `bf816951cdcd380f12eab6ac7fcec1e5ffed9411aff19a3bd293fa033531c13f`，未发布。
