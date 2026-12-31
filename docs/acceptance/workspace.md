# M17 独立重建验收

开发目录运行 `python -B -m mind workspace build` 后，使用 `python -B -X utf8 tests/verify_workspace.py` 检查实际压缩包。脚本使用一次性目录，忽略 Python 环境变量和用户站点包。包内没有 SQLite 数据库，目录旁没有 GIF 或 GKD。测试使用本机 Python 和 Node.js，没有模拟断网或在第二台计算机上运行。

## 验收结果

- 2,856 个文件，5,787 条记录。初次建库、对照清单和再次重建均得到版本 `9bba2b05782bffdd4c3c698c808f88bddfbd3a5e77fb92f9feceb70df92c6aa0`。
- 三个领域保留 submitted 状态，未改变审核决定。原有 DIAG-020、DIAG-021 缺少 EXP-013、EXP-014 的警告仍可见。
- CPU 运行包重建得到 122 项任务。抽测 LAB-020 的检查、指标和产物与历史一致，INNO-10 的指标复现成功。其余任务本次仅验证装载。
- 在临时中文路径安装 Skill，doctor 版本和工作区一致，PCSS 可查实验引用。MAGE 和 CocosAirJS 均生成 AT-02 方案及排除原因，未执行引擎。测试结束后卸载临时 Skill。
- 修改一份 GKD 知识文件后，workspace verify 报出文件变化，索引逐字节不变。原项目资产对照无新增、修改或删除。

## 交付基线

| 文件 | SHA-256 |
|---|---|
| dist/graphics-mind-workspace.zip | `92024aa60cbb8425fcf7552e94e7e222b4f2586cbc0cc8afed172a42f20c2afb` |
| dist/graphics-mind.zip | `4d22ce3d36478b697967659c165472dd5ad660ef7b956425f5385b1e76230775` |

两份包仅供本地使用。工作区保留构建所需的原始输入、运行依赖、许可、审核记录与证据，未镜像旧项目的所有资产。按原始 ID 和文件组织的输入仍保留来源语义，独立重建通过不代表所有领域已正式接管。哈希用于核对内容，不能证明签发人身份。
