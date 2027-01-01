"""Append-only GKD proposals. Only reviewed revisions enter the active index."""
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sqlite3

from migration.sources import HOME, check, digest, packed
from . import evolution_types, index, workspace, runner

ROOT = HOME / "knowledge/evolution"


def parser(commands):
    cmd = commands.add_parser("evolution")
    actions = cmd.add_subparsers(dest="action", required=True)
    for name in ("status", "list", "stale", "propose", "validate", "review", "promote", "rollback"):
        sub = actions.add_parser(name)
        sub.add_argument("--json", action="store_true")
        if name == "list":
            sub.add_argument("--status")
        if name == "propose":
            sub.add_argument("file", type=Path)
        if name in ("validate", "review", "promote"):
            sub.add_argument("candidate_id")
        if name == "validate":
            sub.add_argument("--regression-passed", action="store_true", help="兼容旧命令，实际依据由验证方案确定")
            sub.add_argument("--regression-suite", default="")
        if name == "review":
            sub.add_argument("--reviewer", required=True)
            decision = sub.add_mutually_exclusive_group(required=True)
            decision.add_argument("--approve", action="store_true")
            decision.add_argument("--reject", action="store_true")
        if name in ("promote", "rollback"):
            sub.add_argument("--actor", required=True)
        if name in ("review", "promote", "rollback"):
            sub.add_argument("--comment", default="")
        if name == "rollback":
            sub.add_argument("--to-version", type=int)


def history():
    check(ROOT.resolve().is_relative_to(HOME.resolve()), "演进目录越界")
    candidates, active = {}, []
    last, count, versions, rollbacks = None, 0, 0, 0
    for count, file in enumerate(sorted(ROOT.glob("*.json")), 1):
        raw = file.read_bytes()
        event = json.loads(raw)
        sha = digest(raw)
        check(file.name == f"{count:06d}-{sha}.json" and event["parent"] == last, "演进记录丢失或发生变更")
        last = sha
        action = event["action"]
        if action == "rollback":
            rollbacks += 1
            while active and active[-1]["version"] != event["version"]:
                withdrawn = active.pop()
                candidates[withdrawn["id"]].update(status="ROLLED_BACK", rollback=event)
            check((active[-1]["version"] if active else 0) == event["version"], "回退目标不是祖先版本")
            continue
        cid = event["id"]
        if action == "propose":
            check(cid not in candidates, "候选 ID 已存在")
            candidates[cid] = event["candidate"]
            continue
        c = candidates[cid]
        if action == "validate":
            c.update(status=event["status"], validation=event)
        elif action == "review":
            check(c["status"] == "VALIDATED" and event["actor"].casefold() != c["proposed_by"].casefold(),
                  "候选未通过验证或缺少独立审核")
            c.update(status=event["status"], review=event)
        else:
            versions += 1
            check(action == "promote" and event["version"] == versions and c["status"] == "APPROVED"
                  and event["actor"].casefold() != c["proposed_by"].casefold(), "晋升流程异常")
            c.update(status="PROMOTED", promoted_version=versions)
            active.append(event)
    return dict(candidates=candidates, active=active, last=last, count=count, versions=versions,
                current_version=active[-1]["version"] if active else 0, rollbacks=rollbacks)


def apply(src, manifest):
    active = history()["active"]
    if not active:
        return
    for event in active:
        key, body = event["body"]["id"], event["body"]
        for path, sha in event["proof"]["evidence"].items():
            check(digest(workspace.read(src.root, path)) == sha, f"已晋升证据变化 {key} {path}")
        prior = src.docs.get(key)
        check((digest(packed(prior[1])) if prior else None) == event["base"], f"演进基线冲突 {key}")
        sha = digest(packed(body))
        if prior:
            row = prior[0]
            check(row["kind"] == "gku" and not row.get("domain_version"), "领域版本与演进记录冲突")
            row.setdefault("upstream_sha256", row["sha256"])
        else:
            kind = event["kind"]
            path = f"knowledge/{body['domain']}/{key}.json" if kind == "gku" else f"experience/{key.lower()}.json"
            row = dict(source="gkd", relative_path=path, record_id=key, kind=kind, sha256=sha)
            manifest["items"].append(row)
            manifest["counts"]["gkd"]["knowledge" if kind == "gku" else "experience"] += 1
        row.update(disposition="promoted", review_status="promoted", evolution_version=event["version"],
                   body_sha256=sha, candidate_id=event["id"])
        src.docs[key] = row, body
    manifest["items"].sort(key=lambda r: (r["source"], r["record_id"]))
    manifest["evolution"] = dict(version=active[-1]["version"], sha256=digest(packed(active)))


def propose(data, records, state):
    check(isinstance(data, dict), "候选文件必须为 JSON 对象")
    kind = data["kind"]
    check(kind in ("gku", "experience"), "候选类型无效")
    number = len(state["candidates"]) + 1
    while f"CAND-{number:03d}" in state["candidates"]:
        number += 1
    cid = data.get("id") or f"CAND-{number:03d}"
    check(re.fullmatch(r"CAND-[a-zA-Z0-9_-]+", cid) and cid not in state["candidates"], "候选 ID 无效或重复")
    c = dict(id=cid, kind=kind, status="CANDIDATE", duplicates=[], conflicts=[])
    for field in ("proposed_by", "title", "rationale"):
        check(isinstance(data.get(field), str) and data[field].strip(), f"缺少 {field}")
        c[field] = data[field].strip()
    for field in ("source_ids", "evidence"):
        check(isinstance(data.get(field), list) and data[field] and all(isinstance(s, str) and s.strip()
              for s in data[field]), f"缺少 {field}")
        c[field] = data[field]
    content = data["content"]
    check(isinstance(content, dict) and content and not set(content).intersection(
        {"id", "domain", "status", "sources", "verified_source_hashes", "evolution"}), "正文为空或覆盖保留字段")
    key = data.get("target_gku_id") if kind == "gku" else None
    if kind == "gku":
        check(re.fullmatch(r"GKU-[A-Z0-9]+-[0-9]{4}", key or ""), "需要有效的 target_gku_id")
        domain = data.get("domain")
        check(re.fullmatch(r"D[0-9]{2}", domain or ""), "需要领域编号")
        old = records.get(key)
        if old:
            check(old[0]["kind"] == "gku", "目标不是知识条目")
            check(not old[0].get("domain_version"), "已接管条目请使用 domain revise 和 review")
            check(old[1]["domain"] == domain, "领域不匹配")
            check(all(k in old[1] and type(v) is type(old[1][k])
                      for k, v in content.items()), "知识修订字段或类型无效")
            c["conflicts"].append(dict(type="updates_existing", id=key))
            if all(old[1].get(k) == v for k, v in content.items()):
                c["duplicates"].append(dict(type="identical_content", id=key))
        else:
            example = next(body for row, body in records.values() if row["kind"] == "gku"
                           and not row.get("evolution_version"))
            for k, value in example.items():
                if k not in ("id", "domain", "status", "sources", "verified_source_hashes", "evolution"):
                    check(isinstance(content.get(k), type(value)), f"新增知识字段缺失或类型异常 {k}")
        merged = {**(old[1] if old else {}), **content}
        check(all(merged[k] for k in ("name", "question", "principle", "algorithm")), "缺少必要知识字段")
        c.update(target_gku_id=key, domain=domain)
    else:
        check(all(g in records and records[g][0]["kind"] == "gku" for g in content.get("gkus", [])),
              "经验引用未知知识")
    from . import duplicates
    for other in state["candidates"].values():
        if (other["status"] in ("CANDIDATE", "VALIDATED", "APPROVED") and other["kind"] == kind
                and other["parent_version"] == state["current_version"]):
            check(duplicates.normalized(c["title"]) != duplicates.normalized(other["title"])
                  and not (c["content"] == other["content"] and key == other.get("target_gku_id")),
                  f"存在重复在审提案 {other['id']}")
    related = [(other, body.get("title") or body.get("name") or other)
               for other, (row, body) in records.items() if row["kind"] == kind and other != key]
    c["conflicts"].extend(duplicates.warnings(c["title"], related))
    field = "principle" if kind == "gku" else "fix"
    if isinstance(content.get(field), str):
        claims = ((k, body.get(field)) for k, (row, body) in records.items() if row["kind"] == kind)
        c["conflicts"].extend(duplicates.claim_warnings(content[field], claims))
    title = set(c["title"].casefold().split())
    for other, (row, body) in records.items():
        if row["kind"] != kind or other == key:
            continue
        words = set((body["name"] if kind == "gku" else body["title"]).casefold().split())
        similarity = len(words & title) / len(words | title)
        if similarity >= 0.8:
            c["duplicates"].append(dict(type="near_duplicate_title", id=other, similarity=similarity))
    c.update(content=content, base=digest(packed(records[key][1])) if key in records else None,
             verification=data.get("verification"))
    evolution_types.validate(c, records)
    return c


def proof(c, root, records):
    hashes = {}
    for sid in c["source_ids"]:
        check(sid in records and records[sid][0]["kind"] == "source", f"未登记来源 {sid}")
        hashes[sid] = records[sid][1].get("sha256")
        check(re.fullmatch("[a-f0-9]{64}", hashes[sid] or ""), f"来源缺少摘要 {sid}")
    evidence = {}
    for path in c["evidence"]:
        check(not Path(path).is_absolute() and ".." not in Path(path).parts, "证据路径越界")
        evidence[path] = digest(workspace.read(root, path))
    return dict(sources=hashes, evidence=evidence)


def promote(c, state, event, records, unresolved):
    check(c["status"] == "APPROVED" and event["actor"].casefold() != c["proposed_by"].casefold(),
          "晋升需独立批准，提案者不得自行晋升")
    version = state["versions"] + 1
    if c["kind"] == "gku":
        key = c["target_gku_id"]
        prior = records.get(key)
        check((digest(packed(prior[1])) if prior else None) == c["base"], "提案后目标发生变化")
        body = dict(prior[1]) if prior else {}
        body.update(c["content"])
        sources = list(body.get("sources", []))
        for sid in c["source_ids"]:
            citation = dict(source_id=sid, locator=c["verification"].get("locator", c["verification"].get("lab")))
            if citation not in sources:
                sources.append(citation)
        body.update(id=key, domain=c["domain"], status="ACCEPTED", sources=sources)
    else:
        reserved = set(records) | {w["missing"] for w in unresolved}
        number = 1
        while f"EXP-{number:03d}" in reserved:
            number += 1
        body = c["content"].copy()
        body.setdefault("gkus", [])
        body.update(id=f"EXP-{number:03d}", title=c["title"], source_ids=c["source_ids"], evidence=c["evidence"])
    body.setdefault("verified_source_hashes", {}).update(c["proof"]["sources"])
    body.setdefault("evolution", {}).update(promoted_from=c["id"], version=version,
                                            approved_by=c["review"]["actor"], verification=c["verification"])
    event.update(version=version, body=body, kind=c["kind"], base=c["base"], proof=c["proof"], status="PROMOTED")


def regression(c, manifest, roots):
    spec = c["verification"]
    if spec["type"] == "theory":
        return dict(type="theory", basis=spec["basis"], locator=spec["locator"], runs=[])
    targets = set(c["content"].get("gkus", [])) if c["kind"] == "experience" else {c["target_gku_id"]}
    labs = {r["record_id"]: r for r in manifest["items"] if r["kind"] == "lab" and r["source"] == "gkd"
            and r["relative_path"] in c["evidence"]}
    check(labs and targets and targets <= {k for r in labs.values() for k in r["links"]},
          "回归必须提供覆盖提案知识的实验报告")
    runner.prepare(roots)
    result = runner.command("lab", "run", sorted(labs))
    result["type"] = spec["type"]
    check(not result["failed"], "关联实验未通过")
    for row in result["runs"]:
        comparison = runner.compare_lab(row["run_id"])
        runner.check_comparison(comparison)
        check(not comparison["blockers"], "关联实验有未完成项")
        row["sha256"] = digest(runner.store.record_bytes(row["run_id"]))
        if spec["type"] == "algorithm" and row["key"] == spec["lab"]:
            result["comparison"] = evolution_types.compare(spec, runner.read_run(row["run_id"], "lab"))
    check(spec["type"] != "algorithm" or "comparison" in result, "缺少独立对照结果")
    runner.store.publish(row["run_id"] for row in result["runs"])
    return result


def verify_validation(c, roots):
    result = c.get("validation", {}).get("regression")
    if result and result.get("type") == "theory":
        check(result == regression(c, None, roots), "理论验收依据已变化")
        return
    check(result and result["runs"], "需要重新执行实验验证")
    version = runner.current_runtime(roots)
    for row in result["runs"]:
        run = runner.read_run(row["run_id"], "lab")
        check(run["key"] == row["key"] and run["runtime"] == result["runtime"] == version
              and run["contract"] == runner.contract(version, runner.environment())
              and digest(packed(run)) == row["sha256"], "提案回归证据已过期")


def handle(args, roots):
    state = history()
    items, action = state["candidates"], args.action
    if action == "list":
        rows = [c for c in items.values() if not args.status or c["status"] == args.status.upper()]
        return dict(count=len(rows), candidates=rows)
    root = roots["gkd"]
    with closing(index.snapshot()) as db:
        m = index.meta(db, "manifest")
        records = {k: (json.loads(row), json.loads(raw)) for k, row, raw in
                   db.execute("SELECT id,row,data FROM docs WHERE source='gkd'")}
    check(m.get("evolution", {}).get("version", 0) == state["current_version"]
          and (not state["active"] or m["evolution"]["sha256"] == digest(packed(state["active"]))),
          "演进记录与活动索引不一致")
    if action in ("status", "stale"):
        original = json.loads(workspace.read(root, "evolution/versions/index.json"))
        current = {s["id"]: s.get("sha256") for s in json.loads(workspace.read(root, "registry/sources.json"))["sources"]}
        initial = original["versions"][0]["source_hashes"]
        stale = []
        for key, (row, obj) in records.items():
            if row["kind"] not in ("gku", "experience"):
                continue
            for sid, sha in obj.get("verified_source_hashes", initial if row["kind"] == "gku" else {}).items():
                if sid not in current or current[sid] != sha:
                    stale.append(dict(gku=key, source_id=sid, recorded_hash=sha, current_hash=current.get(sid)))
        if action == "stale":
            return dict(stale=stale, count=len(stale))
        return dict(current_version=state["current_version"], versions=state["versions"] + 1,
                    rollbacks=state["rollbacks"], candidates=dict(Counter(c["status"] for c in items.values())),
                    stale_knowledge=len(stale), upstream_version=original["current_version"])
    from . import relations
    with closing(index.snapshot()) as db:
        concepts = {r[0] for r in db.execute("SELECT end FROM edges WHERE source='gkd' AND relation='requires' "
                                           "AND end LIKE 'CONCEPT:%'")}

    def validate_links(candidate):
        target = candidate.get("target_gku_id")
        prior = records[target][1] if target in records else {}
        body = dict(prior, **candidate["content"], id=target)
        list(relations.links(body, records, candidate["kind"], concepts))

    event = dict(action=action, parent=state["last"], utc=datetime.now(timezone.utc).isoformat())
    check(digest(workspace.read(root, "registry/sources.json")) == m["inputs"]["gkd"]["registry/sources.json"],
          "来源登记已有变化，请先核对并重建索引")
    if action in ("promote", "rollback"):
        check(args.actor.strip(), "需要操作人")
        event.update(actor=args.actor.strip(), comment=args.comment)
    if action == "rollback":
        if getattr(args, "candidate_id", None):
            check(state["active"] and state["active"][-1]["id"] == args.candidate_id, "只能回退最新生效提案")
        ancestors = [0] + [e["version"] for e in state["active"][:-1]]
        version = args.to_version if args.to_version is not None else ancestors[-1]
        check(state["active"] and version in ancestors, "只能回退至祖先版本")
        event.update(version=version, status="ROLLED_BACK")
    elif action == "propose":
        from migration.datasets import unique
        proposal = json.loads(args.file.read_bytes(), object_pairs_hook=unique)
        if hasattr(args, "expected_kind"):
            check(isinstance(proposal, dict) and proposal.get("kind", args.expected_kind) == args.expected_kind,
                  "提案类型与命令不一致")
            proposal["kind"] = args.expected_kind
        c = propose(proposal, records, state)
        validate_links(c)
        check(all(p in m["inputs"]["gkd"] for p in c["evidence"]),
              "需要可随工作区交付的 GKD 证据文件")
        c.update(proof=proof(c, root, records), parent_version=state["current_version"])
        check(all(m["inputs"]["gkd"].get(p) == sha for p, sha in c["proof"]["evidence"].items()),
              "证据与活动索引不符")
        event.update(candidate=c, id=c["id"], status=c["status"], duplicates=c["duplicates"], conflicts=c["conflicts"])
    else:
        c = items[args.candidate_id]
        event.update(id=c["id"])
        check(c["parent_version"] == state["current_version"], "提案基线已变化，请重新提案")
        validate_links(c)
        evolution_types.validate(c, records)
        check(c["proof"] == proof(c, root, records), "证据或来源发生变化")
        if action == "validate":
            check(c["status"] in ("CANDIDATE", "NEEDS_REVIEW", "VALIDATED"), "当前候选不能校验")
            passed = not c["duplicates"]
            if passed:
                event["regression"] = regression(c, m, roots)
            event.update(status="DUPLICATE" if c["duplicates"] else "VALIDATED" if passed else "NEEDS_REVIEW",
                         suite=args.regression_suite or c["verification"]["type"], passed=passed,
                         source=c["verification"]["type"] if passed else "unverified")
        elif action == "review":
            if args.approve:
                verify_validation(c, roots)
                check(args.comment.strip(), "批准需记录独立复核依据和限制")
            actor = args.reviewer.strip()
            check(c["status"] == "VALIDATED" and actor and actor.casefold() != c["proposed_by"].casefold(),
                  "需通过校验且审核人与提案者不同")
            event.update(actor=actor, status="APPROVED" if args.approve else "REJECTED", comment=args.comment)
        else:
            if c["status"] == "APPROVED":
                verify_validation(c, roots)
            promote(c, state, event, records, m.get("diagnostic_references", {}).get("upstream_missing", m["unresolved"]))
    raw = packed(event)
    path = ROOT / f"{state['count'] + 1:06d}-{digest(raw)}.json"
    with index.replacement(path) as tmp:
        tmp.write_bytes(raw)
    if action in ("promote", "rollback"):
        try:
            index.rebuild(roots, expected=m["domains"], evolving=True)
        except Exception:
            if path.read_bytes() == raw:
                path.unlink()
            raise
    return dict({k: v for k, v in event.items() if k not in ("body", "candidate")},
                failed=int(event["status"] in ("DUPLICATE", "NEEDS_REVIEW")))


def manage(args, roots):
    if args.action in ("list", "status", "stale"):
        return handle(args, roots)
    check(ROOT.resolve().is_relative_to(HOME.resolve()), "演进目录越界")
    ROOT.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(ROOT / "writing.sqlite", timeout=0)) as lock:
        lock.execute("BEGIN IMMEDIATE")
        return handle(args, roots)
