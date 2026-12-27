"""Recompute GKD's five coverage dimensions from local records and evidence."""
import ast
from collections import defaultdict
import re

from .sources import check


def compute(src):
    groups = defaultdict(list)
    for row, obj in src.docs.values():
        groups[row["kind"]].append(obj)
    tests = {}
    failures = []
    evidence = {}

    def resolve(ref):
        path, _, symbol = ref.partition("::")
        if re.fullmatch(r"tests/test_\w+\.py", path):
            if path not in tests:
                tree = ast.parse(src.read(path, binary=True), filename=path)
                tests[path] = {node.name: {fn.name for fn in node.body if isinstance(fn, ast.FunctionDef)}
                               for node in tree.body if isinstance(node, ast.ClassDef)}
            cls, _, method = symbol.partition(".")
            return not cls or cls in tests[path] and (not method or method in tests[path][cls])
        check(not symbol and (path == "algorithms/cpp/tests/test_gkd.cpp" or
              re.fullmatch(r"reports/(labs|verification|performance)/[\w-]+\.json", path)),
              f"未识别的证据引用 {ref}")
        if path not in evidence:
            if path.endswith(".json"):
                report = src.read(path)
                evidence[path] = report.get("ok", True) is True
            else:
                evidence[path] = bool(src.read(path, binary=True))
        return evidence[path]

    def verify(key, refs):
        invalid = [ref for ref in refs if not resolve(ref)]
        if invalid or not refs:
            failures.append(dict(id=key, missing=invalid or ["verification"]))
            return False
        return True

    units = groups["gku"]
    core = verified = 0
    for unit in units:
        implementation = unit["implementation"]
        eligible = bool(implementation.get("cpu") or implementation.get("gpu"))
        core += eligible
        refs = []
        for part in (unit["verification"].get("test") or "").split(" + "):
            part = part.strip()
            if part.startswith("Test") and refs:
                part = refs[-1].split("::")[0] + "::" + part
            if part:
                refs.append(part)
        if eligible or refs:
            verified += verify(unit["id"], refs) and eligible
    complete = 0
    for task in groups["homework"]:
        ok = verify(task["id"], task.get("verification", []))
        complete += ok and all(task.get(k) for k in ("gku_ids", "deliverable", "required", "bonus"))
    visual = 0
    for obj in groups["visual"]:
        images = [obj.get("evidence", {}).get(k, "") for k in ("reference", "actual", "difference")]
        for path in images:
            check(re.fullmatch(r"assets/renders/visual/[\w-]+\.png", path), f"图像引用异常 {path}")
            check(src.read(path, binary=True).startswith(b"\x89PNG\r\n\x1a\n"), f"图像格式异常 {path}")
        visual += 1
    labs = sum(row["status"] == "passed" and any(a["path"].endswith(".png") for a in row["artifacts"])
               for row, _ in src.labs.values())
    measured = sum(bool(o.get("measured")) for o in groups["optimization"])
    backed = sum(bool(e.get("evidence")) for e in groups["experience"])
    engineering = [len(groups["principles"]) >= 10, len(groups["composition"]) >= 8,
                   measured == len(groups["optimization"]) >= 14, backed == len(groups["experience"]) >= 10,
                   visual == 8, len(groups["lineage"]) >= 10, len(groups["decision"]) >= 10,
                   len(groups["diagnosis"]) >= 10]
    totals = dict(courses=len(groups["course"]), lectures=len(groups["lecture"]),
                  homeworks=len(groups["homework"]), knowledge_units=len(units),
                  algorithms_core_impl=core, labs=len(src.labs), sources=len(groups["source"]))
    counts = dict(courses=totals["courses"], lectures_mapped=sum(bool(l["gku_ids"]) for l in groups["lecture"]),
                  homeworks_complete=complete, knowledge_units=len(units), core_impl_verified=verified,
                  labs_verified_with_images=labs, principles=len(groups["principles"]),
                  compositions=len(groups["composition"]), optimizations_measured=measured,
                  experience_with_evidence=backed, visual_with_evidence=visual, decision_rules=len(groups["decision"]),
                  diagnosis_rules=len(groups["diagnosis"]), evolution_lineages=len(groups["lineage"]))
    levels = bool(units) and all(u["level"] in ("L2", "L3", "L4", "L5", "L6") for u in units)
    pct = dict(knowledge=100.0 * levels, homework=100.0 * complete / max(1, totals["homeworks"]),
               algorithms=100.0 * verified / max(1, core), experiments=100.0 * labs / max(1, totals["labs"]),
               engineering=100.0 * sum(engineering) / len(engineering))
    pct["weighted"] = sum(pct[k] * w for k, w in zip(
        ("knowledge", "homework", "algorithms", "experiments", "engineering"), (.2, .25, .2, .25, .1)))
    historical = src.read("registry/coverage.json")
    current = dict(frozen_denominators=totals, actual_accepted=counts, coverage_pct=pct)
    differences = [k for k in current if current[k] != historical[k]]
    return dict(current, differences=differences, missing=failures, tests=len(tests),
                evidence=len(evidence), scope="GKD 建库时的静态引用与历史报告核验，未复跑上游测试")
