# Graphics Mind

Graphics Mind 是一个本地图形学知识与实验工作区。你可以从画面异常或设备预算出发，比较算法、查看参考实现、追溯实验结果，再决定要在目标设备上验证什么。

**仓库范围**　本仓库提供源码、领域修订、审核记录与实验凭据。完整数据工作区、离线 Skill 和本地索引不随源码分发。仅克隆仓库即可离线运行 PCF 与 PCSS 教学示例。

## 选择使用方式

| 你要做什么 | 推荐入口 | 可以做什么 |
| --- | --- | --- |
| 查算法、比较方案或排查故障 | 离线 Skill | 读取固定版本的知识、实现说明和历史指标 |
| 在新位置恢复完整工作环境 | 独立工作区 | 从包内数据建库、复跑实验、维护版本和生成交付包 |
| 开发功能或维护已有数据 | 开发目录 | 修改程序、运行回归、构建和核验交付包 |
| 浏览知识关系和实验图片 | 本地 Web 控制台 | 在已建库的工作区中只读浏览 |

使用 Python 3.11 或更高版本，SQLite 需支持 FTS5。仅有源码时无法恢复完整知识和审批状态。需要完整数据时使用独立工作区或离线 Skill。

## 实时阴影陪练

可在 Web 导航选择**陪练**，也可以在 PCF 或 PCSS 详情页点击“练一下”。练习依次覆盖等权可见率、半影半径、单变量对照。每轮只出一道题，输入数字、分数、百分比或选项字母即可。Web 切页保留当前练习，刷新即清空。

只有源码时，在交互终端运行 `python -B -m mind --demo learn start`，无需完整索引。示例只含前两个目标。

完整工作区支持本地续学。以下命令按需执行。

```powershell
python -B -m mind learn start --course GAMES202 --lesson GAMES202-RTR-02 --minutes 10 --save
python -B -m mind learn resume
python -B -m mind learn status --json
python -B -m mind learn review
```

输入“提示”获取线索，“答案”查看解法，“跳过”进入下一题，“暂停”退出。省略 `--save` 进行临时练习。只练 PCF 用 `--topic PCF`，直接做 HW1 对照题用 `--mode debug`。分钟数用于估算首轮题量，不会强制中断。多条未完成记录用 `learn resume --session <ID>` 指定。

- **个人记录**存放在 `.local/learning.sqlite`，每个工作区对应一个学习者。保留步骤、提示、结果和日期，不保存原始作答。两次不同会话独立通过不同题目后标为 `verified`，7 天后可复习。该状态仅描述个人表现。
- **单独备份**使用 `python -B -m mind learn export --file .local/study.json`。备份文件不能已存在。恢复到空学习库用 `learn restore --file .local/study.json`。仅恢复自己的可信备份。运行 `learn clear` 先查看范围，再加 `--confirm` 才会清除全部个人学习记录。
- **分步调用**在命令后加 `--json`。保存会话用 `learn answer --session <ID> --turn <当前轮次> --value 1/4 --json`。临时练习或只读 Skill 使用 `learn answer --cursor <上一步游标> --value 1/4 --json`。提示、解法和跳过分别用 `hint`、`show`、`skip` 替换 `answer` 并省略 `--value`。每次从响应读取最新轮次或游标。
- **学习范围**详见[设计与实现边界](LEARNING_COMPANION.md)和[验收记录](reports/m39-m43.md)。试点题目为本项目编排，无法替代正式课程评分。

## 快速开始

### 只有源码时

在仓库根目录依次执行，无需联网、额外软件包或预建索引。

```powershell
python -B -m mind --demo index rebuild
python -B -m mind --demo knowledge get PCSS
python -B -m mind --demo algorithm compare PCF PCSS
python -B -m mind --demo graph trace PCSS
```

所有结果均标记 `scope=demo`。沿 `illustrated_by` 可追到 `DEMO-01`。接收点深度为 8 米，固定半径 1 的三个样本全部被遮挡，PCF 可见率为 0。PCSS 在此例估算半径为 3，七个样本中四个可见。这个一维例子只说明采样差异，不具备领域审批或设备性能依据。

示例数据和实验代码按 [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) 提供，独立写入 `.local/demo.sqlite`。省略 `--demo` 会使用完整工作区，缺少数据时停止。可运行 `python -B tests/verify_demo.py` 离线复查。

### 离线 Skill

在完整的离线 Skill 目录中执行。第一条命令校验副本，第二条命令读取带有审核状态的算法记录。

```powershell
python -B scripts/run.py doctor
python -B scripts/run.py knowledge get GGX --json
```

离线 Skill 只读。要修改知识、复跑实验或切换版本，请使用完整工作区。下文的 `python -B -m mind` 命令均在 Graphics Mind 工作区根目录执行。

### 首次使用独立工作区

将完整的独立工作区包解压到新位置，进入解压后的 `graphics-mind` 目录。

```powershell
python -B -m mind workspace init
python -B -m mind workspace verify
```

`init` 从包内数据重建索引，已有索引时会停止。`verify` 对照交付时的文件摘要、活动版本和审批记录。首次校验请在修改内容之前完成，保留原包作为恢复基线。

### 备份和换机

1. 在完整工作区执行 `python -B -m mind workspace build`，另存 `dist/graphics-mind-workspace.zip` 和对应的 `.sha256`。归档包含输入、领域历史、活动指向、审核记录和证据，限本地使用。新建备份会替换同名文件。
2. 换机后用 `Get-FileHash -Algorithm SHA256 .\graphics-mind-workspace.zip` 对照原摘要，解压到新目录，按上节初始化。执行 `python -B -m mind workspace evidence --json`，查看历史校验、CPU 待复验清单和 GPU 历史记录数。环境匹配仅表示运行条件相符。
3. 仅索引损坏时，先停止写入，再运行 `python -B -m mind workspace recover`。程序按 `knowledge/active.json` 校验重建，保留原索引为 `.local/previous-*.sqlite`。若清单、原始输入或凭据损坏，从最后一份可信备份解压恢复。

维护者首次导入已有材料时可使用 `python -B -m mind workspace import --gif-root <目录一> --gkd-root <目录二>`，再运行 `python -B -m mind index rebuild`。导入拒绝覆盖既有输入，日常命令只读取项目内的 `knowledge/inputs`。

### 已有工作区

```powershell
python -B -m mind doctor
python -B -m mind domain status --json
python -B -m mind algorithm compare PCF PCSS VSM
```

`doctor` 检查基础环境，`domain status` 显示当前活动版本。最后一条命令用于确认索引可以实际查询。

### 本地控制台

```powershell
python -B -m mind web
```

在浏览器中打开终端显示的地址。默认端口为 `8765`，端口占用时可加 `--port 0` 自动选择。按 `Ctrl+C` 停止服务。

控制台支持知识搜索、算法对比、关系追溯、实验图片查看和故障诊断。页面只读，切换索引版本后需重启服务。

## 从一个渲染问题开始

假设你要在移动端实现软阴影，纹理预算为 14 MB，目标图形接口为 WebGL 2。

**1. 查看候选方案和淘汰理由**

```powershell
python -B -m mind recommend --task "移动端软阴影" --device mobile --api webgl2 --memory-mb 14 --json
```

先看候选是否满足预算，再看画质限制和降级选项。没有合格候选时，结果会保留排除原因。

**2. 核对算法和实现**

```powershell
python -B -m mind knowledge get PCSS --json
python -B -m mind graph trace A14-PCSS
python -B -m mind lab get LAB-004 --json
```

查看半影估算公式、采样数和深度单位。不同实现的滤波半径可能使用不同尺度，移植时应核对参数定义。

**3. 排查画面异常**

```powershell
python -B -m mind diagnose "阴影条纹" --json
python -B -m mind diagnose --id FP-02 --json
```

按候选原因逐项检查。若结果包含 `upstream_missing`，对应的原始经验记录缺失。`local_reference` 提供本地对照实验及适用范围。

## 判断一条知识能否采用

`knowledge get PCSS --json` 的结果可以按以下顺序阅读。

| 字段 | 核对重点 |
| --- | --- |
| `review`、`domain_version` | 确认映射主题的审核状态和具体版本 |
| `summary`、`constraints` | 核对算法前提、失效条件和目标场景 |
| `implementation_variants`、`partial_implementations` | 区分算法变体与仅覆盖部分步骤的实现 |
| `experiments`、`performance` | 查明实验覆盖了哪些指标，哪些还需在目标设备上测量 |

截至 2026-12-27，验收快照收录 **667 条知识、3,234 条关系**。阴影、PBR 和时间抗锯齿三个领域通过独立 AI 复审，共晋升 13 条正文。其余 654 条按参考资料管理。采用具体结论前仍需核对来源、适用条件及实验范围。

## 常用查询

| 目的 | 命令 |
| --- | --- |
| 按问题查找资料 | `python -B -m mind assist "TAA 拖影" --intent debug` |
| 搜索课程知识 | `python -B -m mind knowledge search 阴影 --course GAMES202` |
| 查看课程进度 | `python -B -m mind course status GAMES101` |
| 查看算法推导 | `python -B -m mind algorithm explain A14-PCSS` |
| 比较引擎实现 | `python -B -m mind engine compare godot filament` |
| 追溯资料来源 | `python -B -m mind source search filament` |
| 查询研究进展 | `python -B -m mind research status` |
| 查看领域审核状态 | `python -B -m mind domain status` |

使用 `python -B -m mind --help` 查看所有命令。多数查询支持 `--json`，便于保留版本、来源、实现差异和审核信息。

## 实验与基准

先构建 CPU 运行环境，再选择需要复跑的实验。

```powershell
python -B -m mind runtime build
python -B -m mind lab list
python -B -m mind lab run LAB-009 --json
python -B -m mind benchmark list
```

用 `lab run` 返回的运行 ID 执行 `python -B -m mind lab compare <运行ID>`，核对检查项、指标和产物差异。尖括号及其中的文字需替换为实际值。

需要重新生成整套 CPU 验收记录时，执行 `python -B -m mind runtime refresh --json`。该操作会复跑实验和基准，检查通过后更新当前验收清单。

桌面 GPU 基准为可选功能，需要 `wgpu`、`numpy` 和支持时间戳查询的设备。

```powershell
python -B -m mind benchmark run all --gpu --json
```

解释数据时请区分 CPU 参考计算、桌面 GPU 实测和目标设备表现。桌面计时不能直接推算手机帧率。`LAB-001` 的历史采样存在偏差，仅供复现，不能作为 GGX 能量损失的定量依据。

## 工程适配

```powershell
python -B -m mind adapter mage --task AT-02 --device mobile --memory-mb 14 --json
python -B -m mind adapter cocosairjs --task "mobile soft shadow" --api webgl2 --memory-mb 14 --json
```

CocosAirJS 适配需要 Node.js 18 或更高版本。适配器生成工程计划，不直接运行目标引擎。`primary` 为首选路径，`fallback` 为降级备选，`no_eligible_pass` 表示没有满足约束的路径。

## 知识维护与审核

知识查询默认读取最近一次成功构建的索引。审核状态按领域和具体版本记录，引用资料保留各自的证据范围。

```powershell
python -B -m mind domain status --json
python -B -m mind domain diff shadows
python -B -m mind review status shadows --json
python -B -m mind evolution status
```

- **领域修订**使用 `domain revise` 派生新版本，核对差异后用 `domain activate` 切换。保留原版本以便追溯和回退。
- **独立审核**由提案人提交版本和实验凭据，独立审核者批准或驳回。批准后由非提案人执行本地晋升。被驳回的内容需修订后重新送审。
- **单条知识演进**使用 `evolution` 管理提案、验证、审核和回退。按[理论、算法和经验](reports/m33.md)填写 `verification`。已纳入领域版本管理的条目走领域修订流程。
- **回退**使用 `domain rollback` 恢复上一版本。已晋升版本需先撤销晋升。请保留活动索引和版本记录。

执行 `python -B -m mind audit --save --json`，在 `reports/migration.json` 中查看每条参考材料的 `stewardship` 与各批次责任角色。只有 `promoted` 条目通过本地审核。独立数值验证使用 `python -B -m mind ggx verify --json`，保留 LAB-001 历史偏差。桌面 Three.js 软阴影实测见[场景与对照图](reports/m37/README.md)。

## 常见问题

| 现象 | 处理方式 |
| --- | --- |
| 首次启动提示缺少来源 | 先确认当前目录类型。只有源码时可用 `--demo`，完整查询请解压备份初始化 |
| 已有索引，只想查看上次结果 | 执行 `python -B -m mind knowledge get PCSS --snapshot --json`，核对返回的版本与缺失来源 |
| 更换机器后提示实验环境变化 | 保留原包和已审核记录，在可写副本核对 Python、操作系统、CPU 和运行依赖。历史凭据完整时仍可读取。先备份，在副本中执行 `runtime refresh` 复验 CPU，GPU 单独实测 |
| 严格打包被拒绝 | 检查领域是否全部晋升、引用是否已处理、先修关系是否有环，再查看验收报告的阻塞项 |

## 验收与交付

在具备完整数据的工作区中运行以下命令。

```powershell
python -B -m mind knowledge validate --json
python -B -m mind pipeline run --json
python -B -m mind pipeline status --json
```

流水线按任务依赖执行，默认复用输入和产物均未变化的检查结果。`--no-resume` 可强制重新执行。`status` 只显示上次记录。

| 交付形式 | 生成命令 | 用途 |
| --- | --- | --- |
| 独立工作区 | `python -B -m mind workspace build` | 重建索引、维护知识、复跑实验 |
| 离线 Skill | `python -B -m mind skill build --require-promoted` | 生成经过领域状态、引用和先修环检查的只读快照 |
| 验收文档 | `python -B -m mind report generate --json` | 查看知识覆盖、实验依据和待处理事项 |

交付前查看报告中的 `release_ready` 和 `release_blockers`。本地交付就绪不代表所有参考资料都已晋升。本地验收只覆盖报告列出的范围，人工签收、目标设备测试和对外分发许可需分别确认。
