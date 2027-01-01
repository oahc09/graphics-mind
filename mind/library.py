"""Typed lookup over the shared SQLite snapshot."""
from collections import Counter
from datetime import date
import json
from .index import record
from migration.sources import check, digest


def select(db, kinds=(), query="", limit=30):
    q = query.strip().casefold()
    hits = []
    for source, key, row, title, body in db.execute("""
        SELECT d.source,d.id,d.row,s.title,s.body FROM search s
        JOIN docs d ON d.source=s.source AND d.id=s.id ORDER BY d.source,d.id
    """):
        info = json.loads(row)
        if kinds and info["kind"] not in kinds:
            continue
        text = (title + " " + body).casefold()
        if not q:
            rank = 0
        elif q in (key.casefold(), info.get("alias", "").casefold(), title.casefold()):
            rank = 4
        elif q in title.casefold() or q in key.casefold():
            rank = 3
        elif q in text:
            rank = 2
        elif all(token in text for token in q.split()):
            rank = 1
        else:
            continue
        fields = ("course", "lectures", "homeworks", "state", "verdict", "synthetic", "target", "alias")
        hits.append((rank, dict(source=source, id=key, kind=info["kind"], title=title,
                                **{k: info[k] for k in fields if k in info})))
    hits.sort(key=lambda pair: -pair[0])
    return {"total": len(hits), "hits": [item for _, item in hits[:limit]]}


def course_view(db, key, action):
    check(key, "需要课程编号")
    cid = key.upper()
    data = record(db, cid, "gkd")
    check(data["origin"]["kind"] == "course", "需要课程编号")
    info = data["data"].copy()
    historical = info.pop("historical_coverage", None)
    lectures, homeworks, units = [], [], []
    for row, raw in db.execute("SELECT row,data FROM docs WHERE source='gkd' ORDER BY rowid"):
        kind = json.loads(row)["kind"]
        if kind == "gku":
            unit = json.loads(raw)
            if cid in unit["courses"]:
                units.append(unit)
        elif kind in ("lecture", "homework"):
            item = json.loads(raw)
            if item["course"] == cid:
                (lectures if kind == "lecture" else homeworks).append(item)
    if action == "status":
        return dict(course=info, lectures=lectures, homeworks=homeworks)
    if data["origin"].get("relative_path") == "intake/events.jsonl":
        return dict(course=cid, lectures_total=len(lectures), gku_count=len(info["gku_ids"]),
                    scope="课程级关联，未逐讲验证")
    return dict(course=cid, lectures_total=len(lectures), lectures_mapped=sum(bool(l["gku_ids"]) for l in lectures),
                homeworks_total=len(homeworks), homeworks_with_deliverable=sum(
                    bool(h.get("deliverable") and h["gku_ids"]) for h in homeworks),
                gku_count=len(units), gku_levels=dict(Counter(g["level"] for g in units)),
                domains=sorted({g["domain"] for g in units}), historical_overall=historical)


def sources(db, args):
    rows = [(s, json.loads(data)) for s, row, data in db.execute("SELECT source,row,data FROM docs")
            if json.loads(row)["kind"] == "source"]
    if args.action == "search":
        words = (args.key or "").lower().split()
        check(words and 1 <= args.limit <= 5000, "需要关键词且 limit 在 1 至 5000 之间")
        hits = []
        for source, item in rows:
            fields = ("id", "title", "url", "license_name", "type", "quota_group", "course", "author", "license")
            text = " ".join([str(item.get(k) or "") for k in fields] + (item.get("technical_domains") or [])).lower()
            if all(w in text for w in words):
                hits.append(dict(source=source, **item))
        return dict(total=len(hits), hits=hits[:args.limit])
    check(not args.key, "verify 核对全部本地来源")
    gif = {r["id"]: r["verification"] for s, r in rows if s == "gif"}
    gkd = {r["id"]: r for s, r in rows if s == "gkd"}
    bad, unavailable = [], []
    for key, item in gkd.items():
        if not all(item.get(k) for k in ("url", "author", "course", "tier", "type", "license",
                                         "usage_scope", "access_status", "registration_status")):
            bad.append(key)
        if item.get("access_status") == "fetched":
            if item.get("http_status") != 200 or not item.get("sha256"):
                bad.append(key)
        else:
            unavailable.append(key)
            if item.get("registration_status") not in ("UNAVAILABLE_REGISTERED", "NEEDS_RETRY"):
                bad.append(key)
    units = [json.loads(d) for r, d in db.execute("SELECT row,data FROM docs WHERE source='gkd'")
             if json.loads(r)["kind"] == "gku"]
    missing = [g["id"] for g in units if not g["sources"] or any(
        ref["source_id"] not in gkd for ref in g["sources"])]
    today = date.today()
    stale = [k for k, v in gif.items() if (today - date.fromisoformat(v["checked_at"])).days > 7]
    native = [r for s, r in rows if s == "mind"]
    invalid = [r["id"] for r in native if digest(r["excerpt"].encode()) != r["sha256"]]
    return dict(scope="本地登记与历史日志，未联网复验", failed=len(set(bad)) + len(missing) + len(invalid),
                **({"mind": dict(entries=len(native), invalid=invalid)} if native else {}),
                gif=dict(entries=len(gif), by_result=dict(Counter(r["result"] for r in gif.values())),
                         stale_over_7_days=len(stale), as_of=today.isoformat()),
                gkd=dict(sources_total=len(gkd), sources_fetched=len(gkd)-len(unavailable),
                         unavailable=unavailable, traceable_gku=len(units)-len(missing),
                         missing=missing, invalid=sorted(set(bad))))


def query(db, manifest, args, gif_root=None):
    cmd, action, key = args.cmd, args.action, args.key
    if cmd in ("shader", "visual") or cmd == "engine" and action != "list" or action == "plan":
        from .engineering import query as engineering
        return engineering(db, manifest, args)
    if cmd == "source":
        return sources(db, args)
    if cmd == "course" and action in ("status", "coverage"):
        return course_view(db, key, action)
    kinds = {"course": ("course",), "research": ("innovation", "research-task"),
             "engine": ("engine",), "library": [args.kind] if args.kind else []}[cmd]
    if action == "status":
        rows = [r for r in manifest["items"] if r["kind"] in kinds]
        evidence = [r for r in manifest["items"] if r["kind"] == "research-evidence"]
        if gif_root:
            root = gif_root.resolve()
            for r in evidence:
                path = (root / r["relative_path"]).resolve()
                check(path.is_relative_to(root), "研究证据路径越界")
                current = digest(path.read_bytes()) if path.is_file() else None
                r.update(current_sha256=current, stale=current != r["expected"])
        return dict(scope="历史 CPU 原型与仿真，未进行设备实测",
                    evidence_check="live" if gif_root else "snapshot",
                    evidence_records=len(evidence), needs_revalidation=[r for r in evidence if r["stale"]],
                    verdicts=dict(Counter(r["verdict"] for r in rows if "verdict" in r)),
                    states=dict(Counter(r["state"] for r in rows if "state" in r)),
                    blocked=[r["record_id"] for r in rows if r.get("state") == "BLOCKED"])
    if action in ("list", "search"):
        check(action != "search" or key and key.strip(), "需要查询词")
        check(1 <= args.limit <= 5000, "limit 取值范围为 1 至 5000")
        return select(db, kinds, key or "", args.limit)
    check(key, "需要原始 ID 或引擎名")
    source, sep, token = key.partition(":")
    hit = record(db, token if sep else key, source.lower() if sep else None)
    info, obj = hit["origin"], hit["data"]
    check(not kinds or info["kind"] in kinds, "记录与所选类型不匹配")
    if info["kind"] == "course":
        hit["units"] = [dict(id=r["record_id"], kind=r["kind"]) for r in manifest["items"]
                        if r.get("course") == obj["id"]]
    if info["kind"] == "innovation":
        hit["scope"] = "上游历史 CPU 原型或仿真，保留失败记录与原有结论"
    if info["kind"] == "case":
        hit["scope"] = "合成条件的规则评估" if info["synthetic"] else "手工场景的规则评估"
    return hit
