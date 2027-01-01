"""Resolve typed references and project reviewed changes into the query graph."""
from migration.sources import check, digest, packed


def identifiers(values, field):
    check(isinstance(values, list) and all(isinstance(v, str) and v.strip() == v and v for v in values)
          and len(set(values)) == len(values), f"{field} 必须是不重复的非空字符串列表")
    return values


def links(body, docs, kind, concepts):
    if kind == "experience":
        for key in identifiers(body.get("gkus", []), "gkus"):
            check(key in docs and docs[key][0]["kind"] == "gku", f"经验引用未知知识 {key}")
            yield "references", key
        return
    for course in identifiers(body.get("courses", []), "courses"):
        check(course in docs and docs[course][0]["kind"] == "course", f"未登记课程 {course}")
        yield "applied_in", "COURSE:" + course
    for item in identifiers(body.get("prerequisites", []), "prerequisites"):
        if item in docs and docs[item][0]["kind"] == "gku":
            check(item != body.get("id"), "不能依赖自身")
            yield "requires", item
        else:
            concept = "CONCEPT:" + item.removeprefix("CONCEPT:")
            check(concept in concepts, f"未知先修知识或概念 {item}")
            yield "requires", concept


def edge(src, manifest, row, relation, target):
    link = row["record_id"], relation, target
    if link in src.edges:
        return
    entry = dict(row, kind="edge", record_id=packed(link).decode(), record_sha256=digest(packed(link)))
    src.edges[link] = entry
    manifest["items"].append(entry)
    manifest["counts"][row["source"]]["edges"] += 1


def project(src, manifest):
    from .audit import cycles
    concepts = {b for _, rel, b in src.edges if rel == "requires" and b.startswith("CONCEPT:")}
    changed = set()
    for key, (row, body) in src.docs.items():
        if not row.get("evolution_version"):
            continue
        changed.add(key)
        wanted = set(links(body, src.docs, row["kind"], concepts))
        for citation in body.get("sources", []):
            sid = citation["source_id"]
            check(sid in src.docs and src.docs[sid][0]["kind"] == "source", f"未知来源 {sid}")
            wanted.add(("cites", sid))
        for sid, sha in body.get("verified_source_hashes", {}).items():
            check(sid in src.docs and src.docs[sid][1].get("sha256") == sha, f"来源摘要变化 {sid}")
            wanted.add(("cites", sid))
        for link in list(src.edges):
            a, rel, b = link
            if a == key and rel in ("requires", "applied_in") and (rel, b) not in wanted:
                manifest["items"].remove(src.edges.pop(link))
                manifest["counts"]["gkd"]["edges"] -= 1
        for relation, target in sorted(wanted):
            edge(src, manifest, row, relation, target)
    if changed:
        check(not any(changed.intersection(path) for path in cycles(src.edges)), "演进引入了先修环")
