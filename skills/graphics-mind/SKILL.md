---
name: graphics-mind
description: 用 Graphics Mind 进行图形学专题陪练和课程自测，离线查询图形学算法、推导、渲染故障及选型依据。适用于阴影、抗锯齿、光照、材质和 GPU 预算等工程问题，不用于生成插画或常规界面设计。
license: MIT for original code. Bundled knowledge and third-party materials retain their own licenses.
compatibility: Python 3.11+ with SQLite FTS5. Requires the offline bundle or an indexed Graphics Mind workspace. Node.js 18+ for CocosAirJS only.
allowed-tools: "Read Bash(python -B scripts/run.py:*)"
metadata:
  author: "oahc09"
  version: "1.0.0"
  last-updated: "2026-12-31"
  keywords: "graphics, rendering, shaders, troubleshooting, GAMES202, soft shadows"
  description_en: "Query graphics algorithms offline, diagnose rendering issues, compare techniques under GPU budgets and practice graphics topics and review course material."
  description_zh: "离线查询图形学算法、排查渲染故障、按 GPU 预算比较方案，或进行图形学专题陪练和课程自测。"
---

# Graphics Mind

使用 Python 3.11+。以下命令中的脚本路径相对于本技能目录，跨项目时使用脚本绝对路径。无需安装依赖或联网。首次使用可执行 `python -B scripts/run.py doctor`。

- 查原理、推导或实现时用 `python -B scripts/run.py knowledge search GGX --json`，再用 `knowledge get A11-GGX --json` 读取原始记录。按需用 `graph trace A11-GGX --json` 追踪依据。搜索不命中时尝试通用英文术语或原始 ID。
- 排查故障时用 `python -B scripts/run.py diagnose "TAA 拖影" --json`，区分不同来源的候选原因，优先给出能区分原因的检查。缺失的经验引用不得作为证据。
- 做技术选型时用 `python -B scripts/run.py recommend --task "移动端软阴影" --device mobile --api webgl2 --memory-mb 14 --json`。按用户提供的约束替换参数，未知预算就省略。自动排序和工程候选分开解释，检查前提、排除原因与降级选项。规则无法支持结论时说明待测项。
- 比较软阴影时用 `python -B scripts/run.py algorithm compare PCF PCSS VSM --json`。也可按 GGX、IBL、TAA 查主题。按 `comparison[].members.labs` 给出的 ID 执行 `python -B scripts/run.py lab get LAB-009 --json` 核对历史指标，区分 GIF 的三位编号与 GKD 的两位编号。
- 组合效果用 `library search 液态玻璃 --kind composition`，再用 `library get COMP-01` 查看顺序、冲突和移动降级。优化模式和演进谱系的类型分别为 `optimization`、`lineage`。历史计时只有在工作负载一致时才可比较，合成选型案例不能作实测证据。
- 仅在用户主动请求陪练时使用 `python -B scripts/run.py learn start --json`。可加 `--topic PCF`、`PCSS`、`VSM`、`GGX`、`IBL` 或 `TAA`。随读自测用 `learn read --record gkd:GAMES202-RTR-02 --json`，也支持实验编号如 LAB-004。先展示 prompt，等待尝试再用 notes 和 linked 核对，不给自评打分。判分题一次展示一个问题，保留返回的 cursor。后续使用 `learn answer --value 1/4 --cursor <上一步游标> --json`，或将 answer 和 value 部分换为 hint、show、skip。每步更新游标，给出反馈和依据。暂停时说明当前目标与下一步。只读副本不写进度，不能把自评或临时练习当作正式成绩。
- 查课程用 `course get GAMES101`，用 `library get GAMES101-L01` 找到相关知识。引擎研究用 `engine inspect filament`。适配任务用 `library get MAGE-AT-01`，区分接口约定和运行证据。
- 生成工程方案用 `adapter mage --task AT-02 --memory-mb 14 --json`，或 `adapter cocosairjs --task AT-02 --api webgl2 --json`（需要 Node.js 18+）。按实际预算替换参数，默认移动端。只把 primary 作为首选，fallback 为备选。没有合格方案时说明限制。输出是 EffectPlan，不能当作已在引擎执行。reference_only 中的着色器只供对照。
- 查研究进度用 `research status`，查看提案用 `research get INNO-03`。分别说明假设、对照、失败记录、结论与局限。离线包只读，无法执行引擎、自动晋升经验或运行 GPU 基准。

默认先给最相关的三条以内结果，附来源 ID 和关键限制。区分历史 CPU 实验、参考代码、设备实测与推断。L 等级和 V 等级分别引用。文件路径以来源项目为基准，包中仅包含查询快照，不保证附带外部实现或图像。
