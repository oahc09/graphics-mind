"""Reconcile published records with structured inputs and active domain versions."""
from collections import Counter, defaultdict
from contextlib import closing
import json

from migration.sources import HOME, check, digest, packed
from . import index
from .decision import replay
from .validation import validate

REPORT = HOME / "reports/migration.json"


def cycles(edges):
    # Only prerequisite edges impose a learning order. Report DFS cycle witnesses.
    graph = defaultdict(list)
    for start, relation, end in edges:
        if relation.lower() == "requires":
            graph[start].append(end)
    seen, stack, found = set(), [], []

    def visit(key):
        if key in stack:
            found.append(stack[stack.index(key):] + [key])
        elif key not in seen:
            seen.add(key)
            stack.append(key)
            for child in sorted(graph.get(key, [])):
                visit(child)
            stack.pop()

    for key in sorted(graph):
        visit(key)
    return found


def stewardship(db, records, version, unresolved):
    """Assign all remaining references without changing any approval."""
    labs = defaultdict(list)
    for key, raw in db.execute("SELECT id,row FROM labs ORDER BY id"):
        row = json.loads(raw)
        for target in row["links"]:
            labs[row["source"] + ":" + target].append(key)
    promoted = {k for k, r in records.items() if r["review"] == "promoted"}
    neighbors = defaultdict(set)
    for source, a, b in db.execute("SELECT source,start,end FROM edges"):
        a, b = source + ":" + a, source + ":" + b
        if a in promoted:
            neighbors[b].add(a)
        if b in promoted:
            neighbors[a].add(b)
    batches = {}
    for key, row in sorted(records.items()):
        if key in promoted:
            continue
        kind = row["type"]
        if neighbors[key] or "LAB-001" in labs[key]:
            name, owner = "01-dependencies", "渲染算法维护者"
        elif kind in ("engineering", "engineering-pattern", "visual-effect", "failure-pattern",
                      "hardware", "performance-model"):
            name, owner = "02-engineering", "工程案例维护者"
        elif kind in ("gku", "theory"):
            name, owner = "03-foundations", "课程与理论维护者"
        else:
            name, owner = "04-implementations", "算法与着色器维护者"
        batch = batches.setdefault(name, dict(owner_role=owner, rollback=version, decisions=Counter(),
                                              conflicts=[], scope=Counter()))
        gaps = []
        if "LAB-001" in labs[key]:
            gaps.append("GGX 历史积分存在偏差，须按 ggx verify 独立复核")
        if row["dependency_review"]:
            gaps.append("先修关系需复核")
        if row["review"] != "unreviewed":
            gaps.append("领域尚未晋升，遵守原审核隔离状态")
        if gaps:
            batch["conflicts"].append(key)
        if kind == "gku" and not labs[key]:
            gaps.append("未直接关联实验，按知识类型补证")
        decision = "needs_evidence" if gaps else "retain_reference"
        batch["decisions"][decision] += 1
        batch["scope"][kind] += 1
        row["stewardship"] = dict(batch=name, decision=decision, labs=labs[key],
                                  neighbors=sorted(neighbors[key]),
                                  reasons=gaps or ["保留原始出处，尚无独立审批"])
    pending = sum(b["decisions"]["needs_evidence"] for b in batches.values())
    reviewed = len(promoted)
    check(sum(sum(b["scope"].values()) for b in batches.values()) + reviewed == len(records),
          "接管批次与正文数量不一致")
    return dict(maintained=len(records), reviewed=reviewed, needs_evidence=pending,
                retain_reference=len(records)-reviewed-pending, unresolved=len(unresolved), batches=batches)


def audit(roots, save):
    sources, manifest = index.verified(roots)
    records, licenses, warnings = {}, {}, {}
    version = manifest["version"]
    with closing(index.snapshot()) as db:
        check(index.meta(db, "manifest") == manifest, "索引与当前输入不一致，请重新建库")
        cases = replay(db, manifest, "audit")
        for source, src in sources.items():
            license_file = "LICENSE" if source in ("gif", "mind") else "LICENSE-CONTENT"
            license_path = (src.root / license_file).resolve()
            check(license_path.is_relative_to(src.root), "许可路径越界")
            licenses[source] = dict(path=license_file, sha256=digest(license_path.read_bytes()))
            edges = {(a, r, b): json.loads(row) for a, r, b, row in db.execute(
                "SELECT start,relation,end,row FROM edges WHERE source=?", (source,))}
            check(edges == src.edges, f"{source} 图谱与原始关系不符")
            warnings[source] = cycles(edges)
            flagged = {key for path in warnings[source] for key in path}
            for key, (row, body) in src.docs.items():
                if not row["relative_path"].startswith("knowledge/"):
                    continue
                target = source + ":" + key
                record = index.record(db, key, source)
                check(record["origin"] == row and record["data"] == body, f"正文与索引不符 {target}")
                records[target] = dict(source=source, legacy_id=key, type=row["kind"],
                    path=row["relative_path"], position=row.get("position"), license=license_file,
                    source_sha256=row["sha256"], upstream_sha256=row.get("upstream_sha256", row["sha256"]),
                    body_sha256=digest(packed(body)), domain_version=row.get("domain_version"),
                    decision=row["disposition"], review=row.get("review_status", "unreviewed"),
                    dependency_review=key in flagged)
        ownership = stewardship(db, records, version, manifest["unresolved"])
    check(len(records) == sum(c["knowledge"] for c in manifest["counts"].values()), "知识映射数量异常")
    gif = validate(sources["gif"], manifest)
    summary = dict(version=version, stewardship=ownership, coverage=manifest["coverage"], case_replay=cases, gif_validation=gif,
                   failed=gif["failed"] + cases["failed"] + len(manifest["coverage"]["missing"]) + len(manifest["coverage"]["differences"]),
                   knowledge=len(records), decisions=dict(Counter(
        r["decision"] for r in records.values())), edges=sum(len(s.edges) for s in sources.values()),
        dependency_cycles=warnings, unresolved=manifest["unresolved"], licenses=licenses,
                   diagnostic_references=manifest.get("diagnostic_references", {}),
        records_sha256=digest(packed(records)))
    if save:
        with index.replacement(REPORT) as tmp:
            tmp.write_bytes(packed(dict(summary=summary, records=records)))
    return summary
