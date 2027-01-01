"""Run GKD's portable IR generators against the active Graphics Mind snapshot."""
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from migration.sources import HOME, check, digest, packed
from .index import record

PYTHON = ("__init__", "decision", "diagnosis", "graph", "registry", "resolver", "paths", "assist")
ASSESSMENT = ("gkd/capability.py", "tests/capability_testset.json")
FILES = ("adapters/mage/adapter.py", "adapters/cocosairjs/adapter.mjs",
         "skills/graphics-knowledge/routing.yaml",
         "registry/devices.json", *("gkd/" + name + ".py" for name in PYTHON))

# The MAGE plan omits rejected candidates. Query its own decision module
# with the same inputs inside the isolated workspace to preserve reasons.
MAGE_SCRIPT = """
import json, os, sys
sys.path.insert(0, os.getcwd())
from adapters.mage.adapter import plan
from gkd.decision import recommend
inputs = json.loads(sys.argv[1])
result = plan(**inputs)
result["excluded"] = [
    dict(name=c["name"], memory_mb=c["memory_mb"], excluded_reasons=c["excluded_reasons"],
         reason=" / ".join(c["excluded_reasons"]))
    for c in recommend(**inputs)["candidates"] if not c["eligible"]
]
print(json.dumps(result))
"""


def files(root):
    base = root.resolve()
    data = {}
    for name in FILES:
        path = (base / name).resolve()
        check(path.is_relative_to(base), "适配器路径越界")
        data[name] = path.read_bytes()
    return data


def prepare(work, db, root):
    modules = files(root)
    if root == HOME / "planners":
        sums = json.loads((HOME.parent / "checksums.json").read_bytes())
        for name, data in modules.items():
            check(sums["core/planners/" + name] == digest(data), f"适配器文件已变更 {name}")
    for name, data in modules.items():
        target = work / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    rules = {}
    diagnoses = []
    for key, row, raw in db.execute("SELECT id,row,data FROM docs WHERE source='gkd' ORDER BY id"):
        info = json.loads(row)
        if info["kind"] == "decision":
            rules[key] = json.loads(raw)
        elif info["kind"] == "diagnosis":
            diagnoses.append(json.loads(raw))
        elif info["kind"] in ("gku", "composition", "optimization"):
            folder = "knowledge" if info["kind"] == "gku" else info["kind"]
            target = (work / info["relative_path"]).resolve()
            check(target.is_relative_to(work / folder) and target.suffix == ".json", "知识路径越界")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(raw)
    edges = [dict(source=a, type=r, target=b) for a, r, b in db.execute(
        "SELECT start,relation,end FROM edges WHERE source='gkd'")]
    for name, obj in (("decision/rules.json", {"rules": list(rules.values())}),
                      ("diagnosis/rules.json", {"rules": diagnoses}), ("graph/edges.json", {"edges": edges})):
        target = work / name
        target.parent.mkdir(exist_ok=True)
        target.write_bytes(packed(obj))
    return rules, digest(packed({k: digest(v) for k, v in modules.items()}))


RESOLVE_SCRIPT = """
import json, os, sys
sys.path.insert(0, os.getcwd())
from gkd import resolver
cmd, action, queries, options = json.loads(sys.stdin.read())
query = " ".join(queries)
if action == "dependencies":
    unit = resolver.get_unit(query)
    result = resolver.dependencies(unit["id"], **options) if unit else None
elif action == "candidates":
    result = dict(rows=resolver.algorithm_compare(queries))
elif cmd == "algorithm":
    result = dict(algorithms=resolver.algorithm_search(query, **options))
else:
    hits = resolver.search(query, **options)
    result = dict(hits=[dict(source="gkd", title=r["name"], **r) for r in hits])
print(json.dumps(result))
"""


def resolve(db, args, root):
    check(all(q.strip() for q in args.queries), "需要非空查询")
    options = {}
    if args.action == "dependencies":
        check(1 <= args.depth <= 32, "依赖深度范围为 1 至 32")
        options["depth"] = args.depth
    elif args.action == "search":
        if args.limit:
            options["limit"] = args.limit
        if args.cmd == "knowledge":
            options.update(course=args.course, level=args.level, domain=args.domain)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp).resolve()
        _, revision = prepare(work, db, root)
        proc = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", "-c", RESOLVE_SCRIPT],
                              cwd=work, input=packed([args.cmd, args.action, args.queries, options]),
                              capture_output=True, timeout=30)
        check(proc.returncode == 0, "知识检索模块运行失败，请核对 GKD 依赖")
        result = json.loads(proc.stdout)
    check(result is not None, "未找到知识单元")
    check(result.get("rows", True), "没有匹配的算法候选")
    if args.cmd == "knowledge" and args.action == "search" and not args.level:
        for key, raw in db.execute("SELECT id,data FROM docs WHERE source='mind' ORDER BY id"):
            body = json.loads(raw)
            if body["kind"] != "concept" or (args.course and args.course not in body["courses"]):
                continue
            if args.domain and body["domain"].upper() != args.domain:
                continue
            if all(q.casefold() in raw.decode().casefold() for q in args.queries):
                result["hits"].append(dict(source="mind", **body))
        if args.limit:
            result["hits"] = result["hits"][:args.limit]
        if any(hit["source"] == "mind" for hit in result["hits"]):
            return dict(result, resolver_version=revision, scope="GKD + Graphics Mind")
    return dict(result, resolver_version=revision, scope="GKD")


def plan(db, manifest, args, root):
    engine = args.engine
    api = args.api or ("webgl2" if engine == "cocosairjs" else "gles3" if args.device == "mobile" else "vulkan")
    check(args.task.strip(), "需要渲染任务或 AT 编号")
    if engine == "cocosairjs":
        check(api == "webgl2", "CocosAirJS 适配器仅生成 WebGL2 计划")
        check(args.quality != "ultra", "CocosAirJS 只提供 low、balanced 和 high 档位")
    for x in (args.memory_mb, args.frame_budget_ms):
        check(x is None or math.isfinite(x) and x > 0, "预算必须为有限正数")
    task = args.task.strip()
    mapping = None
    for row in manifest["items"]:
        if row["kind"] != "adapter-task" or row["target"] != engine:
            continue
        item = record(db, row["record_id"], "gkd")["data"]
        if task.casefold() in {s.casefold() for s in (row["task"], row["record_id"], item["name"], item["example_request"])}:
            mapping = item
            task = item["example_request"]
            break
    check(not task.upper().startswith("AT-"), "找不到适配任务编号")
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp).resolve()
        rules, revision = prepare(work, db, root)
        if engine == "mage":
            inputs = dict(task=task, device=args.device, api=api, quality=args.quality,
                          memory_mb=args.memory_mb, frame_budget_ms=args.frame_budget_ms,
                          dynamic=True, width=1920, height=1080)
            command = [sys.executable, "-I", "-B", "-X", "utf8", "-c", MAGE_SCRIPT, json.dumps(inputs)]
        else:
            node = shutil.which("node")
            check(node, "CocosAirJS 计划生成需要安装 Node.js 18+")
            command = [node, "adapters/cocosairjs/adapter.mjs"]
            command += ["--task", task, "--device", args.device, "--api", api, "--quality", args.quality]
        proc = subprocess.run(command, cwd=work, capture_output=True, encoding="utf8", errors="replace", timeout=30)
        check(proc.returncode in (0, 1) and proc.stdout.strip(),
              (proc.stderr.strip().splitlines() or ["适配器未返回计划"])[-1])
        result = json.loads(proc.stdout)
    check(result["adapter"] == engine and result["task"] == task, "计划归属不匹配")
    known = {r["record_id"] for r in manifest["items"] if r["source"] == "gkd" and r["kind"] == "gku"}
    rule = rules.get((result.get("rule") or {}).get("id"), {})
    candidates = {c["name"]: c for c in rule.get("candidates", [])}
    selected, excluded = [], result.get("excluded", [])
    for step in result["passes"]:
        candidate = candidates[step["name"]]
        check(set(step["knowledge"]) <= known, "计划含未知知识 ID")
        if args.memory_mb is not None and candidate["memory_mb"] > args.memory_mb:
            excluded.append(dict(name=step["name"], memory_mb=candidate["memory_mb"],
                                 reason="超出内存预算", excluded_reasons=["超出内存预算"]))
            continue
        step["memory_mb"] = candidate["memory_mb"]
        step["order"] = len(selected) + 1
        step["role"] = "fallback" if selected else "primary"
        if api in ("webgl2", "gles3"):
            step["reference_only"] = [p for p in step["shader_refs"] if p.endswith((".wgsl", ".comp"))]
            step["shader_refs"] = [p for p in step["shader_refs"] if p not in step["reference_only"]]
        selected.append(step)
    result.update(passes=selected, excluded=excluded, planner_version=revision, engine_executed=False,
                  task_mapping=mapping, request=args.task, status="planned" if selected else "no_eligible_pass")
    result["inputs"].update(memory_mb=args.memory_mb, frame_budget_ms=args.frame_budget_ms)
    result["notes"].append("仅生成工程方案。Shader 路径供参考，未核验完整实现或在引擎中运行。帧预算需实测。")
    return result
