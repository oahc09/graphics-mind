# M21 课程、算法与来源对照

本轮新索引版本为 `a41563b8ce1597100e0daba9e2ba41c8a298daf92a50d2a7cb40a92eb6779d7c`。新增课程总表、讲次总表、作业总表、历史覆盖率、许可表及 GIF 核验日志共 6 份输入，仍为 5,787 条逻辑记录。旧目录资产对照无变化。三个领域保持 submitted。

## 课程与检索

- 在 15 门课程中比对登记信息、160 讲和 79 份作业的内容及顺序。首次发现 GAMES101-Final 被字母排序提前，改用导入顺序后全部相等。按课程重新统计知识单元、等级与领域。讲次均有映射，作业均有交付描述和映射。GAMES101 有 19 讲、10 份作业和 37 个知识单元。
- 历史全局加权分 100 来自 GKD 的 registry/coverage.json。当前命令没有复跑其全部作业测试、工程证据与加权审计。
- 对照当前 GKD resolver，阴影、GGX、rasterization 的课程、领域、L5 联合过滤分别得到 6、2、4 条结果，原字段和顺序全部相符。对照 shadow、GGX、TAA、sampling 的实现检索与候选比较，候选分别为 1、3、2、8 项。GKU-MAT-0002、GKU-SHADOW-0004、GKU-POST-0001 四层先修关系与直接依赖者均一致。
- 依据 [能力对照表](../../registry/capabilities.json)，旧入口中已有替代流程 13 项，部分覆盖 17 项。全局审计仍须单独对齐。

## 来源追溯

GIF 历史核验日志共 199 条，196 条记为 verified、3 条为 registered。截至 2026-12-27 均超过 7 天。GKD 的 63 条登记与许可表一致，139 个知识单元的来源均可定位。59 条有历史获取记录，另 4 条不可用，分别为 SRC-GAMES101-ASSIGN1、SRC-GAMES101-BROKEN、SRC-RTR4-BOOK、SRC-ARM-MALI-GUIDE。没有重新访问外部网址。

## 本地交付

独立工作区复验通过。离线安装后核对 GAMES101 期末作业顺序、139 个知识单元的来源和 shadow 实现检索，另通过 Web 与 CLI 一致性、运行包恢复及两种工程方案回归。

单元回归 `Ran 11 tests in 121.411s`，结果 OK。流水线 7 项通过，失败与阻塞均为 0。独立重建包和 Skill 的 SHA-256 如下。

- `909c404517f4c170ab7c7a7fcd5acb11f6ecfb73bf3c15a63387220a896731e5`
- `ea0cfee1d7a2beb94d0fb38c34be1e7bcce41dfe7f403ad3b37c21bebbbfa22e`
