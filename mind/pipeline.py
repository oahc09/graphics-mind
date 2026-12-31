"""Local build checkpoints. A passed task never signs a domain review."""
from collections import Counter
from contextlib import closing
from datetime import date, datetime, timezone
import json
import sqlite3
import zipfile

from migration.sources import HOME, check, digest, packed
from . import adapters, assistance, audit, gpu, index, runner, skill, workspace
from . import report as reporting

STATE = HOME / ".local/pipeline.json"
CAPABILITY = HOME / "reports/capability.json"
CPU = runner.CPU_REPORT
DEPS = {"index": [], "audit": ["index"], "runtime": ["index"],
        "evidence": ["runtime"], "extension": ["runtime"], "skill": ["audit"],
        "capability": ["index"], "report": ["audit", "capability"],
        "workspace": ["skill", "evidence", "extension", "report"]}


def selection(only):
    names = set(DEPS) if only is None else {s.strip() for s in only.split(",")}
    check(names <= DEPS.keys(), f"未知任务 {sorted(names - DEPS.keys())}")
    for name in reversed(DEPS):
        if name in names:
            names.update(DEPS[name])
    return [name for name in DEPS if name in names]


def hashes(root, patterns):
    data = {}
    for pattern in patterns:
        for path in root.glob(pattern):
            rel = path.relative_to(root).as_posix()
            if rel not in data:
                data[rel] = digest(workspace.read(root, rel))
    return data


def inputs(name, roots):
    if name == "index":
        if workspace.LOCK.exists() and not index.DB.exists():
            return [json.loads(workspace.LOCK.read_bytes())["version"], digest(index.LESSONS.read_bytes())]
        return [index.verified(roots)[1]["version"], digest(index.LESSONS.read_bytes())]
    if name == "audit":
        return [hashes(roots["gif"], workspace.GIF_VALIDATION + runner.FILES["gif"]),
                digest(workspace.read(roots["gkd"], "LICENSE-CONTENT"))]
    if name == "evidence":
        return [digest(CPU.read_bytes()), runner.environment(),
                hashes(HOME, ("evidence/records/*/*", "evidence/acceptance/gpu-acceptance.json"))]
    if name == "runtime":
        return {s: hashes(root, (*runner.FILES[s], *workspace.EXTRA[s])) for s, root in roots.items()}
    if name == "capability":
        return hashes(roots["gkd"], adapters.FILES + adapters.ASSESSMENT)
    if name == "report":
        return [date.today().isoformat(), digest(workspace.read(roots["gkd"], reporting.HISTORY)),
                digest(packed(gpu.verify(roots["gif"]))) if gpu.REPORT.exists() else None]
    if name == "skill":
        return [hashes(HOME, (*skill.SOURCES, "registry/learning/*.jsonl")),
                hashes(roots["gkd"], adapters.FILES + ("LICENSE-CODE",))]
    if name == "workspace":
        return [hashes(HOME, workspace.LOCAL), {s: digest(workspace.read(root, f"tools/{s}.py"))
                                               for s, root in roots.items()}]


def outputs(name, result):
    if name in ("skill", "workspace"):
        archive = skill.ARCHIVE if name == "skill" else workspace.ARCHIVE
        paths = [archive, archive.with_suffix(".zip.sha256")]
    elif name == "index":
        paths = [index.DB, index.domains.ACTIVE]
    elif name == "report":
        paths = [reporting.SUMMARY, reporting.PAGE, reporting.ARCHIVE, reporting.ARCHIVE.with_suffix(".zip.sha256")]
    elif name in ("extension", "evidence"):
        runs = {}
        for run in result["runs"]:
            runner.read_run(run["run_id"], run["kind"])
            runs["run:" + run["run_id"]] = digest(runner.store.record_bytes(run["run_id"]))
        return runs
    else:
        paths = [{"runtime": runner.RUNTIME, "audit": audit.REPORT,
                  "capability": CAPABILITY}[name]]
    return {p.relative_to(HOME).as_posix(): digest(p.read_bytes()) for p in paths}


def execute(name, roots):
    if name == "index":
        if workspace.LOCK.exists() and not index.DB.exists():
            return workspace.manage("init", roots)
        return index.rebuild(roots)
    if name == "audit":
        return audit.audit(roots, True)
    if name == "report":
        return reporting.generate(roots, json.loads(audit.REPORT.read_bytes())["summary"],
                                  json.loads(CAPABILITY.read_bytes()))
    if name == "capability":
        with closing(index.snapshot()) as db:
            report = assistance.execute(db, index.meta(db, "manifest"), roots["gkd"])
        check(sum(bool(r["hit"]) for r in report["routing"]) == report["retrieval"]["top3_hit"],
              "路由命中与检索评估不一致")
        with index.replacement(CAPABILITY) as tmp:
            tmp.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf8")
        return dict(retrieval=report["retrieval"], summary=report["summary"])
    if name == "runtime":
        return runner.prepare(roots)
    if name == "evidence":
        report = json.loads(CPU.read_bytes())
        with zipfile.ZipFile(runner.RUNTIME) as z:
            runtime = runner.runtime(z)
            check(runtime["version"] == runner.current_runtime(roots), "运行包与依赖不一致")
            with closing(index.snapshot()) as db:
                current_labs = {k: json.loads(row) for k, row in db.execute("SELECT id,row FROM labs")}
            expected = {(job["kind"], key) for key, job in runtime["jobs"].items()
                        if job["kind"] in ("lab", "benchmark")}
        for item in report["runs"]:
            key = item["kind"], item["key"]
            check(key in expected, f"重复或未知证据 {key}")
            expected.remove(key)
            rec = runner.read_run(item["run_id"], item["kind"])
            runner.verify_run(rec, report, runtime["version"])
            check(rec["source"] == runtime["jobs"][rec["key"]]["source"], "实验来源不一致")
            if item["kind"] == "lab":
                check(index.run_baseline(rec)[0] == current_labs[rec["key"]], "实验输入已变化，需复跑")
                runner.check_comparison(runner.compare_lab(item["run_id"]))
            raw = runner.store.record_bytes(item["run_id"])
            check(rec["key"] == item["key"] and rec["status"] == item["status"]
                  and rec["index_version"] == report["index_version"] and rec["runtime"] == report["runtime"]
                  and digest(raw) == item["sha256"], f"历史证据不一致 {key}")
        check(not expected, f"缺少历史证据 {sorted(expected)}")
        return dict(runs=report["runs"], historical=True, environment=workspace.evidence(roots))
    if name == "extension":
        result = runner.command("extension", "run", ["all"])
        check(not result["failed"] and len(result["runs"]) == 5, f"扩展实验失败 {result['runs']}")
        return dict(runs=[dict(kind=name, **row) for row in result["runs"]])
    if name == "skill":
        return skill.manage("build", None, roots)
    return workspace.build(roots)


def run(names, roots, resume, state):
    code = hashes(HOME, ("mind/*.py", "migration/*.py"))
    results = {}
    tasks = state["tasks"]

    def save():
        with index.replacement(STATE) as tmp:
            tmp.write_bytes(packed(state))

    for name in names:
        if any(results[d] in ("failed", "blocked") for d in DEPS[name]):
            results[name] = "blocked"
            tasks[name] = dict(status="blocked", deps=DEPS[name])
            save()
            continue
        old = tasks.get(name, {})
        task = dict(status="running", attempts=old.get("attempts", 0) + 1,
                    started=datetime.now(timezone.utc).isoformat())
        try:
            deps = [(tasks[d]["input"], tasks[d]["outputs"]) for d in DEPS[name]]
            if name == "workspace":
                with closing(index.snapshot()) as db:
                    index.archive_labs(db, index.meta(db, "manifest")["version"])
            basis = inputs(name, roots)
            task["input"] = digest(packed([code, deps, basis]))
            if resume and old.get("status") == "passed" and task["input"] == old["input"]:
                try:
                    if outputs(name, old["result"]) == old["outputs"]:
                        results[name] = "skipped"
                        continue
                except (OSError, ValueError, KeyError):
                    pass
            tasks[name] = task
            save()
            result = execute(name, roots)
            check(not result.get("failed"), f"{name} 存在未通过的校验，请检查审计报告")
            if name == "index":
                check([result["version"], digest(index.LESSONS.read_bytes())] == basis, "建库过程中输入版本变化，请重新运行")
            if name != "index":
                check(basis == inputs(name, roots), f"{name} 构建时输入发生变化")
            task.update(status="passed", result=result, outputs=outputs(name, result))
        except (ValueError, OSError, KeyError, TypeError, sqlite3.Error, zipfile.BadZipFile) as exc:
            task.update(status="failed", error=str(exc))
        tasks[name] = task
        results[name] = task["status"]
        save()
    counts = Counter(results.values())
    return dict(ok=not counts["failed"] and not counts["blocked"], results=results,
                **{s: counts[s] for s in ("passed", "skipped", "failed", "blocked")},
                errors={k: tasks[k]["error"] for k in results if results[k] == "failed"},
                review="separate", checkpoint=STATE.relative_to(HOME).as_posix())


def manage(args, roots):
    if args.action == "tasks":
        return dict(tasks=[dict(id=k, deps=v) for k, v in DEPS.items()], count=len(DEPS))
    if args.action == "status":
        return json.loads(STATE.read_bytes()) if STATE.exists() else dict(tasks={})
    names = selection(args.only)
    STATE.parent.mkdir(parents=True, exist_ok=True)
    # SQLite releases this writer lock even after process termination.
    with closing(sqlite3.connect(STATE.with_suffix(".lock.sqlite"), timeout=0)) as lock:
        lock.execute("BEGIN IMMEDIATE")
        state = json.loads(STATE.read_bytes()) if STATE.exists() else dict(tasks={})
        return run(names, roots, not args.no_resume, state)
