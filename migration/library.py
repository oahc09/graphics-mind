"""Import original summaries and mappings. Never fetch third-party source material."""
from collections import Counter

from .sources import check, digest, packed


def add(src, kind, obj, position=None, **extra):
    key = obj["id"]
    check(key and key not in src.docs, f"重复 ID {key}")
    check(obj.get("title") or obj.get("name"), f"缺少名称 {key}")
    refs = obj.get("gkus", obj.get("gku_ids", obj.get("gku", [])))
    check(set(refs) <= src.docs.keys(), f"{key} 缺少知识引用 {sorted(set(refs)-src.docs.keys())}")
    if obj.get("lab"):
        check(obj["lab"] in src.labs, f"{key} 实验引用无效")
    src.docs[key] = src.item(key, kind, position, record_sha256=digest(packed(obj)), **extra), obj
    src.library_counts[kind] += 1


def courses(src):
    registry = {c["id"]: c for c in src.read("registry/courses.json")["courses"]}
    coverage = src.read("registry/coverage.json")
    units = {kind: {r["id"]: r for r in src.read(f"registry/{kind}s.json")[kind + "s"]}
             for kind in ("lecture", "homework")}
    for path in sorted(src.root.glob("courses/*/manifest.json")):
        course = path.parent.name
        prefix = "courses/" + course + "/"
        manifest = src.read(prefix + "manifest.json")
        info = registry.pop(course)
        check(all(info.get(k) == v for k, v in manifest.items() if k not in ("lectures", "homeworks")),
              f"课程登记不一致 {course}")
        check(manifest["id"] == course and set(manifest["source_ids"]) <= src.docs.keys(), f"{course} 来源异常")
        add(src, "course", dict(info, historical_coverage=dict(
            weighted=coverage["coverage_pct"]["weighted"], generated_at=coverage["generated_at_utc"])),
            lectures=len(manifest["lectures"]), homeworks=len(manifest["homeworks"]))
        mapping = src.read(prefix + "mapping.json")
        check(mapping["course"] == course, "课程映射错误")
        for kind in ("lecture", "homework"):
            rows = src.read(prefix + kind + "s.json")
            check(rows == manifest[kind + "s"], f"{course} 课程清单不同步")
            check({r["id"]: r["gku_ids"] for r in rows} == mapping[kind + "_to_gku"], f"{course} 映射不同步")
            for i, row in enumerate(rows):
                check(units[kind].pop(row["id"]) == row, f"课程总表不一致 {row['id']}")
                check(row["course"] == course, f"{course} 归属错误")
                add(src, kind, row, i, course=course)
    check(not registry and not any(units.values()), "课程总表存在未导入记录")


def gkd(src):
    for i, p in enumerate(src.read("references/papers.json")["papers"]):
        fields = ("id", "title", "authors", "year", "venue", "url", "gku", "access_status", "license")
        add(src, "paper", {k: p[k] for k in fields if k in p}, i)
    courses(src)
    for kind in ("principles", "composition", "visual", "optimization"):
        for path in sorted(src.root.glob(kind + "/*.json")):
            row = src.read(path.relative_to(src.root).as_posix())
            check(row["id"].lower() == path.stem, "文件名与记录 ID 不符")
            add(src, kind, row)
    for i, lineage in enumerate(src.read("evolution/lineages.json")["lineages"]):
        add(src, "lineage", lineage, i)
    for engine in ("mage", "cocosairjs"):
        config = src.read(f"adapters/{engine}/task_mapping.json")
        check(config["adapter"] == engine, "适配器归属异常")
        for task, obj in config["tasks"].items():
            entry = dict(obj, id=engine.upper() + "-" + task, gkus=obj["gkd"], adapter=engine,
                         contract=config["contract"], declared_status=config["runtime_status"])
            add(src, "adapter-task", entry, target=engine, task=task)


def gif(src):
    for path in sorted(src.root.glob("sources/engines/*.json")):
        d = src.read(path.relative_to(src.root).as_posix())
        check(d["source_id"] in src.docs, f"引擎来源缺失 {d['id']}")
        add(src, "engine", d, alias=path.stem)
    for path in sorted(src.root.glob("adapters/*/adapter.json")):
        d = src.read(path.relative_to(src.root).as_posix())
        add(src, "adapter-contract", d, target=d["target"])
    for path in sorted(src.root.glob("innovation/proposals/*.json")):
        proposal = src.read(path.relative_to(src.root).as_posix())
        key = proposal["id"]
        check(key == path.stem, "研究提案名称不符")
        add(src, "innovation", proposal)
        origin, _ = src.docs[key]
        result = src.read(f"innovation/results/{key}/results.json")
        origin.update(result_path=src.path, result_sha256=src.files[src.path], verdict=result["verdict"], artifacts=[])
        for asset in result["artifacts"]:
            src.read(asset, binary=True)
            origin["artifacts"].append(dict(path=asset, sha256=src.files[asset]))
        proposal["historical_result"] = result
        origin["record_sha256"] = digest(packed(proposal))
    for i, obj in enumerate(src.read("research-loop/queue.json")["items"]):
        add(src, "research-task", obj, i, state=obj["state"])
    evidence = src.read("graph/evidence.json")
    check(len({r["id"] for r in evidence}) == len(evidence), "研究证据 ID 重复")
    for row in evidence:
        path = row["artifact"]
        check(path in ("docs/test-report.txt", "sources/verification-log.json") or
              (path.startswith("benchmark/results/") and path.endswith("/visual-metrics.json")) or
              (path.startswith("laboratory/experiments/") and path.endswith("/results.json")),
              f"研究证据路径需要复核 {path}")
        check(".." not in path and "\\" not in path, "研究证据路径异常")
        src.read(path, binary=True)
        src.item(row["id"], "research-evidence", expected=row["hash_sha256"],
                 subject=row["subject"], stale=src.files[path] != row["hash_sha256"])
    experience = src.read("decision/experience.json")
    outcomes = {x["case"]: x for x in experience["records"]}
    check(len(outcomes) == experience["total_experience_records"] == len(experience["records"]), "选型记录数量不符")
    for path in sorted(src.root.glob("decision/cases/*.json")):
        item = src.read(path.relative_to(src.root).as_posix())
        key = item["name"]
        result = outcomes.pop(key)
        if result["rule"] is None:
            check(not result["applicable_rules"] and result["recommended"] is None, "空规则存在推荐")
        else:
            check(result["rule"] in src.docs, "选型规则缺失")
        add(src, "case", dict(item, id="CASE-" + key.upper(), outcome=result,
                              empirical=False), synthetic=bool(item.get("generated")))
    check(not outcomes, "选型案例缺失")


def load(src):
    src.library_counts = Counter()
    registry = "sources/registry.json" if src.name == "gif" else "registry/sources.json"
    if src.name == "gif":
        refs = src.read("sources/verification-log.json")["entries"]
    else:
        refs = src.read("registry/licenses.json")["sources"]
    metadata = {r["source_id"]: r for r in refs}
    check(len(metadata) == len(refs), "来源核验 ID 重复")
    for i, raw in enumerate(src.read(registry)["sources"]):
        fields = ("id", "type", "author", "url", "revision", "license_status", "license_name", "usage_scope",
                  "source_access", "access_status", "version", "course", "technical_domains", "quota_group",
                  "license", "tier", "registration_status", "http_status", "sha256")
        item = {k: raw[k] for k in fields if k in raw}
        ref = metadata.pop(raw["id"])
        if src.name == "gif":
            item["verification"] = {k: ref[k] for k in ("checked_at", "result", "method")}
        else:
            check(all(raw.get(k) == v for k, v in ref.items() if k != "source_id"),
                  f"来源登记与许可不一致 {raw['id']}")
        item["title"] = raw.get("name") or raw.get("url") or raw["id"]
        add(src, "source", item, i)
    check(not metadata, "核验表含未知来源")
    (gif if src.name == "gif" else gkd)(src)
