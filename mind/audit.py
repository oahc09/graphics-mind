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


def audit(roots, save):
    sources, manifest = index.verified(roots)
    records, licenses, warnings = {}, {}, {}
    version = manifest["version"]
    with closing(index.snapshot()) as db:
        check(index.meta(db, "manifest") == manifest, "索引与当前输入不一致，请重新建库")
        cases = replay(db, manifest, "audit")
        for source, src in sources.items():
            license_file = "LICENSE" if source == "gif" else "LICENSE-CONTENT"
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
    check(len(records) == sum(c["knowledge"] for c in manifest["counts"].values()), "知识映射数量异常")
    gif = validate(sources["gif"], manifest)
    summary = dict(version=version, coverage=manifest["coverage"], case_replay=cases, gif_validation=gif,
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
