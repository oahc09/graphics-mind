import argparse
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
import subprocess
import sys

from migration import catalog
from migration.sources import DEFAULTS, RESTORE, check, missing, packed
from .diagnosis import diagnose
from .decision import recommend, QUALITY
from . import assistance, evolution, index, library

LIBRARY = {"library": ["list", "search", "get"], "course": ["list", "get", "status", "coverage"],
           "source": ["search", "verify"],
           "shader": ["search"], "visual": ["analyze"],
           "engine": ["list", "inspect", "compare"], "research": ["list", "status", "get", "run", "plan"]}


def parser():
    p = argparse.ArgumentParser(description="Graphics Mind · 图形知识、实验与领域版本")
    p.add_argument("--demo", action="store_true", help="仅查询独立教学样例")
    cmds = p.add_subparsers(dest="cmd", required=True)
    from . import learning
    learning.parser(cmds)
    evolution.parser(cmds)
    from . import ingest
    ingest.parser(cmds)
    capability = cmds.add_parser("capability")
    capability.add_argument("action", choices=["run"])
    capability.add_argument("--json", action="store_true")
    decision = cmds.add_parser("decision")
    decision.add_argument("action", choices=["evaluate", "audit"])
    decision.add_argument("--case")
    decision.add_argument("--json", action="store_true")
    decision.add_argument("--snapshot", action="store_true")
    ext = cmds.add_parser("extension")
    ext.add_argument("action", choices=["status", "run"])
    ext.add_argument("params", nargs="*")
    ext.add_argument("--json", action="store_true")
    pipeline = cmds.add_parser("pipeline")
    pipeline.add_argument("action", choices=["tasks", "status", "run"])
    pipeline.add_argument("--only")
    pipeline.add_argument("--no-resume", action="store_true")
    pipeline.add_argument("--json", action="store_true")
    audit = cmds.add_parser("audit")
    report = cmds.add_parser("report")
    report.add_argument("action", choices=["generate"])
    report.add_argument("--json", action="store_true")
    audit.add_argument("action", choices=["coverage"], nargs="?")
    audit.add_argument("--save", action="store_true")
    audit.add_argument("--json", action="store_true")
    web = cmds.add_parser("web")
    web.add_argument("--port", type=int, default=8765)
    ggx = cmds.add_parser("ggx")
    ggx.add_argument("action", choices=["verify"])
    ggx.add_argument("--json", action="store_true")
    workspace = cmds.add_parser("workspace")
    workspace.add_argument("action", choices=["build", "init", "verify", "import", "recover", "evidence", "archive"])
    workspace.add_argument("--run-id", action="append")
    for source in DEFAULTS:
        workspace.add_argument("--" + source + "-root", type=Path)
    workspace.add_argument("--json", action="store_true")
    for name in ("doctor", "inventory", "assets", "validate", "index", "knowledge", "algorithm", "graph", "assist", "diagnose", "recommend", "skill", "lab", "domain", "runtime", "benchmark", "adapter", "review", *LIBRARY):
        cmd = cmds.add_parser(name)
        cmd.add_argument("--json", action="store_true")
        if name in LIBRARY:
            cmd.add_argument("action", choices=LIBRARY[name])
            cmd.add_argument("key", nargs="?")
            if name == "source":
                cmd.add_argument("--online", action="store_true", help="显式复核已登记的 GIF 来源")
                cmd.add_argument("--only", help="用英文逗号分隔来源 ID 或分组")
            if name == "engine":
                cmd.add_argument("other", nargs="?")
            if name == "shader":
                cmd.add_argument("terms", nargs="*")
            cmd.add_argument("--kind", help="限定 library 查询的类型")
            cmd.add_argument("--limit", type=int, default=30)
            cmd.add_argument("--snapshot", action="store_true")
        if name in ("inventory", "assets"):
            cmd.add_argument("--save", action="store_true", help=f"保存至 reports/{name}.json")
        if name == "index":
            cmd.add_argument("action", choices=["rebuild"])
        if name == "skill":
            cmd.add_argument("--require-promoted", action="store_true")
            cmd.add_argument("action", choices=["build", "install", "update", "uninstall"])
            cmd.add_argument("destination", nargs="?", type=Path)
        if name == "domain":
            cmd.add_argument("action", choices=["stage", "activate", "rollback", "status", "revise", "diff"])
            cmd.add_argument("domain", nargs="?")
            cmd.add_argument("--version")
            cmd.add_argument("--patch", type=Path)
        if name == "review":
            cmd.add_argument("action", choices=["status", "submit", "approve", "reject", "promote", "revoke"])
            cmd.add_argument("domain")
            cmd.add_argument("--version")
            cmd.add_argument("--actor", default="")
            cmd.add_argument("--note", default="")
        if name == "runtime":
            cmd.add_argument("action", choices=["build", "refresh"])
        if name == "benchmark":
            cmd.add_argument("--gpu", action="store_true", help="执行或比较独立 WGSL 硬件基准")
        if name in ("lab", "benchmark"):
            cmd.add_argument("action", choices=["list", "run", "compare"] + (["get"] if name == "lab" else []))
            cmd.add_argument("params", nargs="*")
        if name in ("knowledge", "algorithm", "graph", "assist", "diagnose", "recommend", "lab", "adapter"):
            cmd.add_argument("--snapshot", action="store_true", help="允许缺少来源时读取旧快照")
        if name in ("recommend", "adapter"):
            if name == "adapter":
                cmd.add_argument("engine", choices=["mage", "cocosairjs"])
                cmd.set_defaults(device="mobile")
            cmd.add_argument("--task", required=True)
            cmd.add_argument("--device", choices=("mobile", "desktop", "unknown"))
            cmd.add_argument("--api")
            cmd.add_argument("--quality", choices=QUALITY, default="balanced")
            cmd.add_argument("--memory-mb", type=float)
            cmd.add_argument("--frame-budget-ms", type=float)
        if name == "assist":
            cmd.add_argument("--intent", choices=assistance.ENTRIES)
            cmd.add_argument("question")
            cmd.add_argument("--device", default="unspecified")
        if name == "diagnose":
            cmd.add_argument("symptom", nargs="*")
            cmd.add_argument("--source", choices=["gif", "gkd"])
            group = cmd.add_mutually_exclusive_group()
            group.add_argument("--id")
            group.add_argument("--symptom", dest="legacy_symptom", nargs="+")
        if name in ("knowledge", "algorithm", "graph"):
            cmd.add_argument("action", choices={"knowledge": ["get", "search", "dependencies", "validate", "audit"],
                                                "algorithm": ["compare", "search", "candidates", "explain"],
                                                "graph": ["trace"]}[name])
            cmd.add_argument("queries", nargs="*" if name == "knowledge" else "+")
            if name in ("knowledge", "algorithm"):
                cmd.add_argument("--limit", type=int)
            if name == "algorithm":
                cmd.add_argument("--source", choices=["gif", "gkd"])
            if name == "graph":
                cmd.add_argument("--depth", type=int, default=2)
                cmd.add_argument("--rel", default="")
                cmd.add_argument("--direction", choices=["in", "out", "both"], default="both")
            if name == "knowledge":
                for field in ("domain", "course", "level"):
                    cmd.add_argument("--" + field, type=str.upper)
                cmd.add_argument("--depth", type=int, default=2)
    return p


def writes_workspace(args):
    action = getattr(args, "action", None)
    if args.cmd in ("ingest", "evolution"):
        return action not in ("template", "draft", "list", "show", "status", "stale")
    if args.cmd in ("domain", "review", "pipeline", "workspace"):
        return action not in ("status", "diff", "tasks", "verify", "evidence")
    return (args.cmd in ("index", "runtime", "skill", "report")
            or (args.cmd == "benchmark" and action == "run" and args.gpu)
            or getattr(args, "save", False))


def run(args):
    if (not getattr(args, "demo", False) and not (index.HOME / "offline.json").is_file()
            and writes_workspace(args)):
        index.DB.parent.mkdir(exist_ok=True)
        with closing(sqlite3.connect(index.DB.with_name("workspace.lock.sqlite"), timeout=0)) as lock:
            try:
                lock.execute("BEGIN IMMEDIATE")
            except sqlite3.OperationalError as exc:
                raise ValueError("工作区正在写入或无法加锁，请稍后重试") from exc
            return dispatch(args)
    return dispatch(args)


def dispatch(args):
    roots = DEFAULTS.copy()
    offline = (index.HOME / "offline.json").is_file()
    if args.cmd == "learn":
        from .learning import run as learn
        return learn(args, offline)
    if getattr(args, "demo", False):
        check(not offline, "只读 Skill 不包含教学样例")
        from .demo import run as demo
        return demo(args)
    if args.cmd == "ggx":
        from .ggx import verify
        return verify()
    if args.cmd == "source" and (args.online or args.only is not None):
        check(args.online and args.action == "verify" and not args.key and not args.kind and not args.snapshot,
              "请使用 source verify --online [--only 分组或ID]")
        check(not offline, "只读 Skill 不支持联网验证")
        from .online import verify
        return verify(roots["gif"], args.only)
    if args.cmd == "knowledge":
        if args.action in ("validate", "audit"):
            check(not offline, "完整知识校验需要开发工作区的规则与证据文件")
            check(not (args.queries or args.snapshot or args.domain or args.course or args.level
                       or args.limit is not None), "完整知识校验不接受查询、筛选或快照参数")
            from .validation import validate
            sources, manifest = index.verified(roots)
            return validate(sources["gif"], manifest)
        check(args.queries, "请提供知识 ID 或检索词")
    if args.cmd == "audit" and args.action == "coverage":
        check(not args.save, "coverage 只读，请使用 audit --save 保存完整审计")
        with closing(index.snapshot()) as db:
            m = index.meta(db, "manifest")
        check("coverage" in m, "快照缺少覆盖统计，请重新建库")
        cov = m["coverage"]
        return dict(cov, version=m["version"], snapshot=True, offline=offline,
                    failed=len(cov["missing"]) + len(cov["differences"]))
    if offline:
        check(not (args.cmd == "lab" and args.action in ("run", "compare")), "离线技能仅查询历史实验")
        check(not (args.cmd == "research" and args.action == "run"), "离线技能只读")
        check(args.cmd in ("doctor", "knowledge", "algorithm", "graph", "assist", "diagnose", "decision", "recommend", "lab", "adapter", *LIBRARY),
              "离线副本仅支持只读查询")
    elif args.cmd == "ingest":
        from . import ingest
        return ingest.manage(args, roots)
    elif args.cmd == "evolution":
        return evolution.manage(args, roots)
    elif args.cmd == "capability":
        with closing(index.snapshot()) as db:
            return assistance.execute(db, index.meta(db, "manifest"), roots["gkd"])
    elif args.cmd == "pipeline":
        from .pipeline import manage
        return manage(args, roots)
    elif args.cmd == "extension":
        from .runner import command
        return command("extension", args.action, args.params or ["all"])
    elif args.cmd == "report":
        from .report import generate
        return generate(roots)
    elif args.cmd == "audit":
        from .audit import audit
        return audit(roots, args.save)
    elif args.cmd == "web":
        from .web import serve
        return serve(args.port, roots, run)
    elif args.cmd == "workspace":
        from .workspace import manage, import_inputs
        check(not offline, "只读 Skill 不支持维护")
        check(not args.run_id or args.action == "archive", "--run-id 仅用于归档")
        if args.action == "import":
            check(args.gif_root and args.gkd_root, "需要 --gif-root 与 --gkd-root")
            return import_inputs(dict(gif=args.gif_root, gkd=args.gkd_root))
        check(not args.gif_root and not args.gkd_root, "外部目录仅用于 workspace import")
        if args.action == "archive":
            from . import evidence
            check(args.run_id, "请指定 --run-id")
            return evidence.publish(args.run_id)
        return manage(args.action, roots)
    elif args.cmd == "skill":
        from .skill import manage
        return manage(args.action, args.destination, roots, args.require_promoted)
    elif args.cmd == "domain":
        from .domains import manage
        return manage(args.action, args.domain, args.version, roots, args.patch)
    elif args.cmd == "review":
        from .review import manage
        return manage(args, roots)
    elif args.cmd == "research" and args.action == "run":
        from . import runner
        return runner.command("research", "run", [args.key])
    elif args.cmd in ("runtime", "benchmark") or (args.cmd == "lab" and args.action in ("run", "compare")):
        from . import runner
        if args.cmd == "runtime":
            return runner.refresh(roots) if args.action == "refresh" else runner.prepare(roots)
        if args.cmd == "benchmark" and args.gpu:
            from . import gpu
            return gpu.command(roots["gif"], args.action, args.params)
        return runner.command(args.cmd, args.action, args.params)
    absent = {} if offline else missing(roots)
    if args.cmd == "doctor":
        check(sys.version_info >= (3, 11), "需要 Python 3.11+")
        with closing(sqlite3.connect(":memory:")) as db:
            db.execute("CREATE VIRTUAL TABLE probe USING fts5(body)")
        if offline:
            base = index.HOME.parent
            from migration.sources import digest
            for name, expected in json.loads((base / "checksums.json").read_bytes()).items():
                path = (base / name).resolve()
                check(path.is_relative_to(base) and digest(path.read_bytes()) == expected, f"副本文件异常 {name}")
            with closing(index.snapshot()) as db:
                m = index.meta(db, "manifest")
                check(db.execute("PRAGMA integrity_check").fetchone()[0] == "ok", "索引损坏")
                return dict(status="OK", mode="offline", version=m["version"], unresolved=m["unresolved"])
        check(not absent, f"缺少来源 {absent}，{RESTORE}")
        return dict(python=sys.version.split()[0], fts5=True, sources=list(roots), status="OK")
    if args.cmd == "index":
        check(not absent, f"缺少来源 {absent}，{RESTORE}")
        if (index.HOME / "workspace.json").exists() and not index.DB.exists():
            from .workspace import manage
            return manage("init", roots)
        return index.rebuild(roots)
    if args.cmd == "assets":
        data = catalog.catalog(roots)
        summary = {s: v["summary"] for s, v in data["sources"].items()}
        result = dict(version=data["version"], summary=summary)
        if catalog.REPORT.exists():
            result["diff"] = catalog.changes(json.loads(catalog.REPORT.read_bytes()), data)
        if args.save:
            with index.replacement(catalog.REPORT) as path:
                path.write_bytes(packed(data))
        if args.json:
            result["sources"] = data["sources"]
        return result
    if args.cmd in ("inventory", "validate"):
        _, manifest = index.verified(roots)
        if args.cmd == "validate":
            warnings = manifest["unresolved"]
            return dict(status="WARN" if warnings else "OK", counts=manifest["counts"],
                        version=manifest["version"], unresolved=warnings)
        if args.save:
            with index.replacement(index.REPORT) as path:
                path.write_bytes(packed(manifest))
        if args.json:
            return manifest
        return dict(counts=manifest["counts"], version=manifest["version"], saved=args.save,
                    unresolved=manifest["unresolved"])
    check(not absent or args.snapshot, f"缺少来源 {absent}，{RESTORE}，可用 --snapshot 查询上次快照")
    with closing(index.snapshot()) as db:
        m = index.meta(db, "manifest")
        if not offline and args.cmd in ("knowledge", "algorithm", "graph") and not args.snapshot:
            from migration.datasets import Dataset
            if all(isinstance(r, Dataset) for r in roots.values()):
                index.check_datasets(db)
        from .domains import ACTIVE, saved, anchor
        if not offline and ACTIVE.exists():
            check(saved() == anchor(m), "索引与活动清单不一致，请核对后执行 workspace recover")
        result = dict(version=m["version"], missing_sources=list(absent), snapshot=True, offline=offline)
        from .review import statuses, blocked
        result["domain_reviews"] = statuses(m)
        result["review_scope"] = "仅标为 promoted 的条目通过本地审核，其他材料仅供参考。"
        withheld = blocked(m)
        if withheld:
            # Read-only inspection of a withheld topic returns its status only.
            if args.cmd in ("recommend", "adapter", "decision"):
                check(False, f"选型依赖完整知识库，已隔离领域 {withheld}")
            if args.cmd == "assist":
                for name, ids in m["mapping"].items():
                    if ids["domain"] in withheld:
                        check(not re.search(r"(?<![A-Z])" + name + r"(?![A-Z])", args.question.upper()),
                              f"已隔离领域 {ids['domain']}")
            db.execute("CREATE TEMP VIEW docs AS SELECT rowid AS rowid,* FROM main.docs WHERE "
                       "coalesce(json_extract(row,'$.review_status'),'') NOT IN ('rejected','revoked')")
            if args.cmd in ("knowledge", "algorithm") and args.action == "get":
                check(len(args.queries) == 1, "请提供一个查询参数")
                key = args.queries[0].upper().split(":")[-1].removeprefix("TOPIC-")
                for topic, ids in m["mapping"].items():
                    if ids["domain"] in withheld and key in [topic, ids["gif"], ids["gkd"], *ids["variants"]]:
                        return dict(result, topic="TOPIC-" + topic, review=result["domain_reviews"][ids["domain"]], withheld=True)
        if args.cmd == "decision":
            from .decision import replay
            result.update(replay(db, m, args.action, args.case))
            return result
        if args.cmd == "adapter":
            from .adapters import plan
            result.update(plan(db, m, args, index.HOME / "planners" if offline else roots["gkd"]))
            return result
        if args.cmd == "algorithm":
            source = getattr(args, "source", None)
            if args.action == "explain" or source == "gif" or (args.action == "compare" and not source
                    and all(re.match(r"^(gif:)?A\d\d(?:-|$)", q, re.I) for q in args.queries)):
                from .engineering import algorithm
                check(source != "gkd", "GKD 详情使用 knowledge get")
                result.update(algorithm(db, args))
                return result
            check(source is None or args.action in ("search", "candidates"), "GKD 比较请用 algorithm candidates")
        if args.cmd in LIBRARY:
            result.update(library.query(db, m, args, None if offline or "gif" in absent else roots["gif"]))
            return result
        if args.cmd == "lab":
            if args.action == "list":
                result["labs"] = [{k: r[k] for k in ("source", "record_id", "title", "status")}
                                  for r in m["items"] if r["kind"] == "lab"]
            else:
                check(len(args.params) == 1, "请指定实验 ID")
                row = db.execute("SELECT row,results FROM labs WHERE id=?", (args.params[0].upper(),)).fetchone()
                check(row, f"未找到实验 {args.params[0]}")
                result.update(lab=json.loads(row[0]), results=json.loads(row[1]))
            return result
        if args.cmd == "recommend":
            result.update(recommend(db, m, args))
            return result
        if args.cmd == "diagnose":
            key = getattr(args, "id", None)
            legacy = getattr(args, "legacy_symptom", None)
            check(not (args.symptom and (key or legacy)), "请只提供一种诊断查询")
            source = getattr(args, "source", None) or ("gif" if legacy else None)
            if key and key.isdigit():
                key = "FP-" + key.zfill(2)
            result.update(diagnose(db, m, key or " ".join(legacy or args.symptom), source, bool(key)))
            return result
        if args.cmd == "assist":
            check(args.question.strip(), "问题不能为空")
            if "gkd" in absent:
                result["routing_note"] = "缺少 GKD 路由模块，仅返回快照检索结果"
            else:
                root = index.HOME / "planners" if offline else roots["gkd"]
                result.update(assistance.execute(db, m, root, args))
            terms = "|".join(map(re.escape, m["mapping"]))
            topics = re.findall(r"(?<![A-Z])(?:" + terms + r")(?![A-Z])", args.question.upper())
            if not topics and re.search("软阴影|soft shadow", args.question, re.I):
                topics = ["PCF", "PCSS", "VSM"]
            if not topics:
                result.update(library.select(db, query=args.question, limit=3))
                if not any(result.get(k) for k in ("hits", "matches", "diagnosis", "candidates", "patterns")):
                    result["note"] = "未匹配，请尝试来源 ID、课程号或更短的术语。"
                return result
            check(not any(m["mapping"][t]["domain"] in withheld for t in topics), "问答涉及隔离领域")
            entries = [index.lookup(db, m, t) for t in dict.fromkeys(topics)]
            result.update(device=result.get("device", args.device), performance=entries[0]["performance"],
                          summaries=[{k: e[k] for k in ("topic", "summary", "constraints", "members", "review", "implementation_variants")}
                                     for e in entries])
            if len(entries) > 1 and all(e["members"]["domain"] == "shadows" for e in entries):
                result["guidance"] = ("建议先用 PCF 建立对照。需要接触硬化时对比 PCSS，"
                                      "需要预滤波时评估 VSM 并检查漏光。选型前在目标设备复测。")
            return result
        if args.cmd == "knowledge" or args.cmd == "algorithm":
            filtered = args.cmd == "knowledge" and any((getattr(args, k, None) for k in ("domain", "course", "level")))
            check(not filtered or args.action == "search", "筛选参数只适用于知识检索")
            limit = getattr(args, "limit", None)
            check(limit is None or args.action == "search" and 1 <= limit <= 5000, "检索 limit 在 1 至 5000 之间")
            if args.action == "dependencies" and args.queries[0].upper().removeprefix("MIND:").startswith("GM-K-"):
                result.update(index.trace(db, args.queries[0], args.depth, "requires", "out"))
                return result
            if filtered or args.action in ("dependencies", "candidates") or (
                    args.cmd == "algorithm" and args.action == "search"):
                from .adapters import resolve
                result.update(resolve(db, args, index.HOME / "planners" if offline else roots["gkd"]))
                return result
        query = args.queries[0]
        if args.action == "compare":
            check(len(args.queries) >= 2, "至少指定两个算法")
            comparison = []
            for q in args.queries:
                entry = index.lookup(db, m, q)
                check("topic" in entry, f"尚未映射算法 {q}")
                check(not entry.get("withheld"), "该领域已隔离")
                comparison.append({k: entry[k] for k in ("topic", "summary", "complexity", "constraints",
                                                          "members", "levels", "performance", "review", "implementation_variants")})
            result["comparison"] = comparison
        else:
            check(len(args.queries) == 1, "请提供一个查询参数")
            if args.action == "get":
                result.update(index.lookup(db, m, query))
            elif args.action == "trace":
                options = getattr(args, "depth", 1), getattr(args, "rel", ""), getattr(args, "direction", "both")
                topic = query.upper().removeprefix("TOPIC-")
                ids = m["mapping"].get(topic)
                if ids:
                    check(ids["domain"] not in withheld, "该专题已隔离")
                    nodes = [ids["gif"], ids["gkd"], *ids["variants"]]
                    graphs = [index.trace(db, node, *options) for node in nodes]
                    edges = {(e["origin"]["source"], e["start"], e["relation"], e["end"]):e
                             for graph in graphs for e in graph["edges"]}
                    result.update(node=topic, roots=nodes, edges=list(edges.values()),
                                  paths=[p for graph in graphs for p in graph["paths"]])
                else:
                    result.update(index.trace(db, query, *options))
            else:
                term = '"' + query.replace('"', '""') + '"'
                rows = db.execute("SELECT source,id,title FROM search WHERE search MATCH ? ORDER BY rank LIMIT ?",
                                  (term, limit or 20)).fetchall()
                if not rows:
                    rows = db.execute("SELECT source,id,title FROM search WHERE instr(title,?) OR instr(body,?) LIMIT ?",
                                      (query, query, limit or 20)).fetchall()
                result["hits"] = [dict(source=s, id=k, title=t) for s, k, t in rows
                                  if not withheld or db.execute("SELECT 1 FROM docs WHERE source=? AND id=?", (s,k)).fetchone()]
        return result


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    args = parser().parse_args()
    try:
        result = run(args)
    except (ValueError, OSError, sqlite3.Error, KeyError, TypeError, subprocess.TimeoutExpired) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    if not args.json and "domain_reviews" in result:
        print("领域审核", result["domain_reviews"])
    if args.json or args.demo:
        sys.stdout.buffer.write(packed(result) + b"\n")
    elif "recommendation" in result:
        pick = result["recommendation"]
        print("候选建议", pick["name"] if pick else "无自动推荐")
        print(result["note"])
        for c in result["candidates"]:
            print(c["name"], c["memory_mb"], "MB", " / ".join(c["excluded_reasons"] or c["limits"]))
        if pick:
            print("降级", pick["degradation"])
        if "engineering" in result:
            eng = result["engineering"]
            print(eng["title"], eng["status"])
            for item in eng["hard_constraints"]:
                print("前提", item["field"], item["op"], item["value"])
            print("工程备选", " / ".join(c["name"] for c in eng["candidates"]))
            print("实测项", " / ".join(eng["required_measurements"]))
        print("来源", " ".join(r["source"] + ":" + r["record_id"] for r in result["rules"]))
        print("快照", result["version"], "缺失来源", result["missing_sources"])
    elif "diagnoses" in result:
        print(result["note"])
        for item in result["diagnoses"]:
            origin = item["origin"]
            print(f"\n{origin['source']}:{origin['record_id']}  {origin['relative_path']}")
            for cause in item["candidates"]:
                print("可能原因", cause.get("cause") or " / ".join(cause["causes"]))
                print("排查", " / ".join(cause["checks"]))
                print("建议", " / ".join(cause["fixes"]))
            if item["unresolved"]:
                print("缺少经验记录", ", ".join(item["unresolved"]))
        print("快照", result["version"], "缺失来源", result["missing_sources"])
    elif "summaries" in result and "intent" not in result:
        print(result["performance"])
        if "guidance" in result:
            print(result["guidance"])
        for entry in result["summaries"]:
            print(entry["topic"], entry["summary"])
            print("来源", entry["members"]["gif"], entry["members"]["gkd"])
        print("快照", result["version"], "缺失来源", result["missing_sources"])
    elif "comparison" in result:
        for entry in result["comparison"]:
            print(entry["topic"], entry["summary"], sep="\n")
            print("时间", entry["complexity"]["time"], "空间", entry["complexity"]["space"])
            print("限制", " / ".join(entry["constraints"]))
            print("来源", entry["members"]["gif"], entry["members"]["gkd"], "\n")
        print(entry["performance"])
        print("快照", result["version"], "缺失来源", result["missing_sources"])
    else:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    return int(bool(result.get("failed")))


if __name__ == "__main__":
    sys.exit(main())
