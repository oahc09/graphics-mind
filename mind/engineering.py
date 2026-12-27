"""Read-only engineering queries over the same snapshot as the offline Skill."""
import json

from migration.sources import check, digest
from .index import record

EFFECTS = {
    "VE-01": "metal 金属", "VE-02": "glass 透明介质", "VE-03": "ceramic plastic",
    "VE-04": "skin hair", "VE-05": "iridescence 虹彩", "VE-06": "liquid-glass liquid_glass 液态玻璃",
    "VE-07": "water 水体", "VE-08": "atmosphere sky 大气", "VE-09": "energy",
    "VE-10": "particle 粒子", "VE-11": "procedural", "VE-12": "2d-lighting 2d",
    "VE-13": "npr", "VE-14": "photography tonemap 颜色",
}
PLANNABLE = {"DISCOVERED", "TRIAGED", "NEEDS_EVIDENCE", "NEEDS_REVALIDATION",
             "RESEARCHING", "DISTILLED", "IMPLEMENTED"}


def docs(db, *kinds):
    for row, data in db.execute("SELECT row,data FROM docs WHERE source='gif' ORDER BY rowid"):
        origin = json.loads(row)
        if origin["kind"] in kinds:
            yield origin, json.loads(data)


def match(db, kind, key):
    key = (key or "").strip().casefold().removeprefix("gif:")
    check(key, "需要名称或编号")
    if kind == "visual-effect":
        key = next((k.casefold() for k, names in EFFECTS.items() if key in names.split()), key)
    options = []
    for origin, obj in docs(db, kind):
        if key in (obj["id"].casefold(), origin.get("alias", "").casefold(), obj["title"].casefold()):
            return dict(origin=origin, data=obj)
        if key in obj["title"].casefold():
            options.append(dict(origin=origin, data=obj))
    check(options, f"未找到 {key}")
    check(len(options) == 1, f"请指定记录编号 {[o['data']['id'] for o in options]}")
    return options[0]


def search(db, words, limit, shader=False):
    check(words and 1 <= limit <= 5000, "需要关键词，limit 取值范围为 1 至 5000")
    kinds = ("shader",) if shader else ("algorithm", "algorithm-category")
    hits = []
    for origin, obj in docs(db, *kinds):
        text = [obj["id"], obj["title"], obj["summary"]]
        if shader:
            text.extend([obj["source_path"], *obj["algorithm_ids"]])
        elif origin["kind"] == "algorithm":
            text.extend([obj.get("problem", ""), *obj.get("tags", [])])
        hay = " ".join(text).casefold()
        if all(word.casefold() in hay for word in words):
            hits.append(obj)
    return dict(total=len(hits), hits=hits[:limit], scope="GIF")


def algorithm(db, args):
    if args.action == "search":
        return search(db, " ".join(args.queries).split(), 30 if args.limit is None else args.limit)
    check(args.action in ("compare", "explain"), "GIF 算法支持 search、explain、compare")
    check(len(args.queries) == 1 if args.action == "explain" else len(args.queries) >= 2, "算法数量不符")
    entries = []
    for token in args.queries:
        hit = record(db, token.upper().removeprefix("GIF:"), "gif")
        check(hit["origin"]["kind"] in ("algorithm", "algorithm-category"), "需要 GIF 算法编号")
        entries.append(hit)
    return entries[0] if args.action == "explain" else dict(algorithms=entries, scope="GIF")


def query(db, manifest, args):
    if args.cmd == "visual":
        return match(db, "visual-effect", args.key)
    if args.cmd == "shader":
        words = " ".join([args.key or "", *args.terms]).split()
        result = search(db, words, args.limit, shader=True)
        files = {r["relative_path"]: r["sha256"] for r in manifest["items"]
                 if r["source"] == "gif" and r["kind"] == "shader-source"}
        result["implementations"] = {h["source_path"]: files.get(h["source_path"]) for h in result["hits"]}
        result["local_overrides"] = {}
        for path in result["implementations"]:
            code = manifest.get("shader_overrides", {}).get("gif:" + path.split("/")[-1])
            if code:
                result["local_overrides"][path] = dict(code=code, sha256=digest(code.encode()))
        return result
    if args.cmd == "engine":
        left = match(db, "engine", args.key)
        if args.action == "inspect":
            check(not args.other, "inspect 只接受一个引擎")
            return left
        right = match(db, "engine", args.other)
        a, b = left["data"], right["data"]
        check(a["id"] != b["id"], "请指定两个不同的引擎")
        x, y = ({i["algorithm_id"] for i in engine["algorithm_index"]} for engine in (a, b))
        return dict(a=a, b=b, common=sorted(x & y), only_a=sorted(x - y), only_b=sorted(y - x),
                    scope="仅比较研究档案中的算法索引，未列出不代表引擎不支持")
    check(not args.key and 1 <= args.limit <= 5000, "研究计划只接受 --limit 1 至 5000")
    rows = [d for _, d in docs(db, "research-task") if d["state"] in PLANNABLE]
    rows.sort(key=lambda r: ({"P0": 0, "P1": 1, "P2": 2}.get(r.get("priority", "P2"), 3), r["id"]))
    return dict(total=len(rows), plan=[{k: r.get(k, "") for k in ("id", "title", "state", "priority", "next_action")}
                                       for r in rows[:args.limit]])
