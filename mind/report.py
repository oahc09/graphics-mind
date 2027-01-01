"""Generate local Markdown reference pages and a scoped acceptance report."""
from collections import Counter
from contextlib import closing
import json
from types import SimpleNamespace

from migration.sources import HOME, check, digest, packed
from . import assistance, audit, gpu, index, library, skill, workspace

ARCHIVE = HOME / "dist/graphics-mind-reports.zip"
SUMMARY = HOME / "reports/acceptance.json"
PAGE = HOME / "reports/ACCEPTANCE.md"
HISTORY = "reports/acceptance.json"


def cell(value):
    return str(value or "").replace("|", "&#124;").replace("\n", " ")


def page(title, origin, data):
    lines = [f"# {title}", "", f"来源 `{origin['source']}:{origin['record_id']}` · "
             f"`{origin['relative_path']}`", ""]
    for key, value in data.items():
        lines.extend([f"## {key}", ""])
        if isinstance(value, str):
            lines.append(value)
        else:
            lines.extend(["```json", json.dumps(value, ensure_ascii=False, indent=2), "```"])
        lines.append("")
    return "\n".join(lines).encode()


def reference(db, version):
    docs = {}
    tables = {kind: [f"# {label}", "", f"快照 `{version}`", "",
                     "| 来源 | ID | 类型 | 标题 |", "|---|---|---|---|"]
              for kind, label in (("knowledge", "知识目录"), ("engines", "引擎档案"))}
    sources = ["# 来源和许可登记", "", "仅汇总本地记录，未联网刷新。", "",
               "| 来源 | ID | 类别 | 标题 | 版本 | 领域或课程 | 许可 | 链接 |", "|---|---|---|---|---|---|---|---|"]
    counts = Counter()
    for source, key, row, raw in db.execute("SELECT source,id,row,data FROM docs ORDER BY source,id"):
        origin = json.loads(row)
        kind = origin["kind"]
        if kind == "source":
            item = json.loads(raw)
            fields = [source, key, item["type"], item["title"], item.get("revision") or item.get("version"),
                      ", ".join(item.get("technical_domains") or []) or item.get("course"),
                      " ".join(filter(None, [item.get("license_status"), item.get("license_name") or item.get("license")])),
                      item["url"]]
            sources.append("| " + " | ".join(map(cell, fields)) + " |")
            counts["sources"] += 1
            continue
        if kind != "engine" and not origin["relative_path"].startswith("knowledge/"):
            continue
        group = "engines" if kind == "engine" else "knowledge"
        item = json.loads(raw)
        title = item.get("title") or item.get("name") or key
        counts[group] += 1
        filename = f"{group}/{source}-{counts[group]:04}.md"
        docs[filename] = page(title, origin, item)
        tables[group].append(f"| {source} | [{cell(key)}]({filename}) | {kind} | {cell(title)} |")
    tables["sources"] = sources
    graph = ["# 图谱摘要", ""]
    for source in ("gif", "gkd", "mind"):
        if source == "mind" and not db.execute("SELECT 1 FROM docs WHERE source=?",(source,)).fetchone():
            continue
        edges = db.execute("SELECT start,relation FROM edges WHERE source=?", (source,)).fetchall()
        graph.extend([f"## {source} · {len(edges)} 条关系", ""])
        counts["edges"] += len(edges)
        for label, values in (("关系类型", (r for _, r in edges)), ("源实体前缀", (a.split("-")[0] for a, _ in edges))):
            graph.extend([label, ""])
            graph.extend(f"- {k} · {v}" for k, v in sorted(Counter(values).items()))
            graph.append("")
    tables["graph"] = graph
    for name, lines in tables.items():
        docs[name + ".md"] = ("\n".join(lines) + "\n").encode()
    return docs, dict(counts)


def generate(roots, summary=None, scores=None):
    summary = summary or audit.audit(roots, False)
    historical = workspace.read(roots["gkd"], HISTORY)
    old = json.loads(historical)
    rows = old["checklist"]
    check(len(rows) == old["checklist_total"] and
          sum(r["status"].startswith("PASS") for r in rows) == old["checklist_pass"], "历史验收统计不符")
    with closing(index.snapshot()) as db:
        m = index.meta(db, "manifest")
        scores = scores or assistance.execute(db, m, roots["gkd"])
        check(m["version"] == summary["version"] == scores["version"], "报告输入版本不一致")
        sources = library.sources(db, SimpleNamespace(action="verify", key=None))
        docs, counts = reference(db, m["version"])
    check(counts["knowledge"] == summary["knowledge"] and counts["edges"] == summary["edges"]
          and counts["sources"] == sources["gif"]["entries"] + sources["gkd"]["sources_total"] + sources.get("mind", {}).get("entries", 0)
          and counts["engines"] == m["counts"]["gif"]["library"]["engine"], "文档覆盖不全")
    from .review import statuses, blocked
    reviews = statuses(m)
    check(not blocked(m), "存在隔离领域，禁止导出正文")
    blockers = [k for k, v in reviews.items() if v != "promoted"]
    if summary["unresolved"]:
        blockers.append("missing_experience")
    if any(summary["dependency_cycles"].values()):
        blockers.append("dependency_cycles")
    failed = summary["failed"] + sources["failed"]
    status = "CHECKS_FAILED" if failed else "LOCAL_CHECKS_PASSED"
    report = dict(version=m["version"], status=status, release_blockers=blockers, release_ready=not failed and not blockers, failed=failed, counts=counts, reviews=reviews,
                  migration=summary, sources=sources, capability=scores, historical_gkd=old,
                  history_sha256=digest(historical), scope="仅本地检查，人工审核、设备和外部模型另验")
    hits = scores["retrieval"]
    if gpu.REPORT.exists():
        report["gpu_evidence"] = gpu.verify(roots["gif"])
    cycles = sum(map(len, summary["dependency_cycles"].values()))
    gif = summary["gif_validation"]
    lines = ["# Graphics Mind 本地验收", "", f"**{status}** · {report['scope']}", "",
             "本地接管阻塞项 " + ("、".join(blockers) or "无"), "",
             f"快照 `{m['version']}`", "", "## 当前检查", "",
             f"- {counts['knowledge']} 条知识，{counts['engines']} 份引擎档案，{counts['edges']} 条关系。",
             f"- GIF 规则校验 {gif['knowledge_total']} 条知识，{gif['validate_errors']} 项错误，{gif['warnings']} 项警告。",
             f"- {counts['sources']} 条来源，登记检查失败 {sources['failed']} 项，未联网刷新。",
             f"- 决策回放 {summary['case_replay']['total']} 例，失败 {summary['case_replay']['failed']} 例。",
             f"- GKD 加权覆盖率 {summary['coverage']['coverage_pct']['weighted']}%，仅按原库统计口径。",
             f"- 固定模板题库检索前三命中 {hits['top3_hit']}/{hits['eligible_items']}。",
             f"- 依赖环记录 {cycles} 条，未处理的经验引用 {len(summary['unresolved'])} 条。",
             "- 领域审核 " + "、".join(f"{k} = {v}" for k, v in sorted(reviews.items())), ""]
    lines.extend(f"- {source} 依赖环 " + " → ".join(path)
                 for source, paths in summary["dependency_cycles"].items() for path in paths)
    lines.extend(f"- {w['rule']} 缺少 {w['missing']}" for w in summary["unresolved"])
    for rule, ref in summary.get("diagnostic_references", {}).get("records", {}).items():
        lines.append(f"- {rule} 的上游 {ref['upstream_missing']} 缺失。本地对照 {ref['id']} 来自 "
                     f"{ref['experiment']}，运行 `{ref['run_id']}`。{ref['scope']}")
    if "gpu_evidence" in report:
        lines.extend(["", "## 桌面 GPU 已归档实测", "",
                      "生成报告时核验已有图像、误差和硬件计时记录。耗时为 GPU pass 中位数，不能用于估算移动端帧率。", "",
                      "| 场景 | 毫秒 | 运行 ID |", "|---|---|---|"])
        lines.extend(f"| {r['key']} | {r['gpu_ms']:.6f} | `{r['run_id']}` |" for r in report["gpu_evidence"]["runs"])
    lines.extend(["", "## GKD 历史清单", "", f"原记录时间 {old['generated_at_utc']}，状态 {old['acceptance_status']}。"
                  "下表保留当时结论，本次未复验其中的设备、引擎和外部模型。", "",
                  "| 序号 | 原验收项 | 历史状态 |", "|---|---|---|"])
    lines.extend(f"| {r['no']} | {cell(r['criterion'])} | {r['status']} |" for r in rows)
    lines.extend(["", "详见 [验收数据](acceptance.json)。", ""])
    body = "\n".join(lines)
    docs["ACCEPTANCE.md"] = (body + "\n[知识目录](knowledge.md) · [来源](sources.md) · "
                             "[引擎](engines.md) · [图谱](graph.md)\n").encode()
    docs["acceptance.json"] = packed(report)
    for s, name in (("gif", "LICENSE"), ("gkd", "LICENSE-CONTENT")):
        docs[f"licenses/{s}/{name}"] = workspace.read(roots[s], name)
    sha = skill.write_archive(docs, ARCHIVE)
    with index.replacement(SUMMARY) as path:
        path.write_bytes(docs["acceptance.json"])
    with index.replacement(PAGE) as path:
        path.write_text(body + "\n[本地文档包](../dist/graphics-mind-reports.zip)\n", encoding="utf8")
    return dict(status=status, failed=failed, version=m["version"], counts=counts,
                release_ready=report["release_ready"], release_blockers=blockers,
                acceptance_report=PAGE.relative_to(HOME).as_posix(),
                archive=ARCHIVE.relative_to(HOME).as_posix(), sha256=sha)
