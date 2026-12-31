# M27 来源在线复核

## 入口和结果

开发工作区显式执行以下命令，先按来源 ID 匹配快照与目录，再访问公开地址。省略 `--online` 时仍只读本地数据。旧登记和旧验证日志不变。

```text
python -B -m mind source verify --online --only SRC-BOOK-001,SRC-ENG-010 --json
```

本次在线实测记录（本地 `reports/source-checks/76f26e7083ec8bc717ccafd0799406b87b3293e78b40f25e825e75ca81fd8263.json`） 保存于 2026-12-26 16:54 UTC。文件名是内容的 SHA-256。该记录对应最终代码，与同目录早期开发复测的记录分开。早期记录中出现的许可未知、误判为双许可和 Git 查询失败均不能作为通过依据。

- SRC-BOOK-001 的 PBRT 页面返回 HTTP 200。这里只验证可访问性。
- SRC-ENG-010 的 Filament 仓库通过公开页面确认默认分支 main 及提交 `e617d5e7de692885c60b940c521f4a9c4eb25e39`。该值与旧登记不同，未自动更新。Git 传输未成功，备用方式要求分支名称与仓库默认分支一致且有完整提交号。对应提交的 LICENSE 返回 HTTP 200，文本识别结果为 Apache-2.0，仅作人工核对线索。
- 已逐项比对六组共 199 条 GIF 来源的登记 URL 和候选目录。分组为 engines 110、standards 21、papers 33、books 17、hardware 10、case-studies 8。联网抽验两条，其余 197 条未联网复核。GKD 来源仍使用原有本地登记检查。

## 失败处理和回归

未登记的 ID、无效分组、单独使用 `--only` 或从只读 Skill 发起联网请求都会被拒绝。受限、限流、不可达及仅取得版本而未识别许可的记录会保留，命令返回非零。报告不保存网页或许可正文。结果仅反映请求时点的公开信息。

已验证分组与 ID 混选去重、HTTP 200/401/403/429/500 与连接失败分类。修正原分类器在 individual 与 submitted 中误匹配 dual 与 mit 的情况，单独检查了 Apache 标题和显式双许可标签。在线访问前释放索引连接，Windows 下与索引重建并行成功。流水线 9 项通过，原项目资产增删改为零。原项目 30 个入口已有 28 个对应实现，仍需完成 GPU 基准和知识演进。

## 交付摘要

| 文件 | SHA-256 |
| --- | --- |
| graphics-mind-workspace.zip | `913ed5b723c541bbfd3399f13f2a3e76268438bb3ea7b92d371b8c56e280f713` |
| graphics-mind.zip | `c7cd19c3bc5d7da3fbcaeb4d6ad20547986d23733ea080386b62212b56ce22d8` |
| graphics-mind-reports.zip | `0c4793ac75f0d34cd6dec3758f8a8a23cb6d2d26a0f27421f89f6279ddcc514e` |
