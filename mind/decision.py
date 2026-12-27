"""Rule-based selection. Never convert heuristic costs into GPU timing."""
import math
import re
import json
from collections import Counter

from migration.sources import check, digest, packed
from .index import record
from .gif_rules import evaluate_rule

GIF_TERMS = {
    "DEC-01": ("pbr", "ibl", "ggx", "材质"),
    "DEC-02": ("shadow", "shadows", "阴影", "pcf", "pcss", "vsm"),
    "DEC-03": ("抗锯齿", "taa", "fxaa", "msaa", "anti-aliasing"),
    "DEC-04": ("blur", "模糊", "kawase"),
    "DEC-05": ("全局光照", "global illumination", "ddgi"),
    "DEC-06": ("文字", "字体", "矢量", "msdf", "font"),
    "DEC-07": ("水体", "海洋", "water", "ocean", "gerstner"),
    "DEC-08": ("glass", "玻璃", "透明", "折射", "refraction"),
}
QUALITY = {"low": 2, "balanced": 3, "high": 4, "ultra": 5}


def evaluate(rules, case):
    problem, context = case.get("problem"), case["context"]
    results = [evaluate_rule(rule, context) for rule in rules
               if not problem or problem in (rule["problem"], rule.get("domain"))]
    applicable = [r for r in results if r["applicable"] and r["chosen"]]
    applicable.sort(key=lambda r: {"high": 0, "medium": 1, "low": 2}.get(r["confidence"], 3))
    chosen = applicable[0] if applicable else {}
    return dict(problem=problem, context=context, rules_considered=len(results), results=results,
                applicable=applicable, recommended=chosen.get("chosen"))


def replay(db, manifest, action, case_name=None):
    rules = [record(db, r["record_id"], "gif")["data"] for r in manifest["items"]
             if r["source"] == "gif" and r["kind"] == "decision"]
    check(rules, "没有 GIF 决策规则")
    if action == "evaluate":
        check(case_name, "需要 --case 案例名称")
        key = case_name.strip().upper().removesuffix(".JSON").removeprefix("CASE-")
        hit = record(db, "CASE-" + key, "gif")
        check(hit["origin"]["kind"] == "case", "案例编号无效")
        case = hit["data"]
        return dict(evaluate(rules, case), origin=hit["origin"], historical=case["outcome"],
                    scope="规则复算，未实测设备性能")
    check(not case_name, "audit 核对所有案例，不接受 --case")
    counts, traces, differences = Counter(), {}, []
    for raw, data in db.execute("SELECT row,data FROM docs WHERE source='gif' ORDER BY id"):
        row = json.loads(raw)
        if row["kind"] != "case":
            continue
        case = json.loads(data)
        result = evaluate(rules, case)
        traces[case["name"]] = digest(packed(result))
        active = result["applicable"]
        expected = case["outcome"]
        actual = dict(case=case["name"], problem=result["problem"], applicable_rules=len(active),
                      recommended=result["recommended"], rule=active[0]["rule_id"] if active else None)
        if row["synthetic"]:
            actual["fallback_candidate"] = None if active else next(
                (f["name"] for r in result["results"] for f in r["fallbacks"]), None)
        else:
            actual["handwritten"] = True
        if expected != actual:
            differences.append(dict(expected=expected, actual=actual))
        counts["synthetic" if row["synthetic"] else "handwritten"] += 1
        counts["recommended" if active else "no_match"] += 1
    check(len(traces) == manifest["counts"]["gif"]["library"]["case"], "案例数量不完整")
    return dict(total=len(traces), rules=len(rules), counts=dict(counts), failed=len(differences),
                differences=differences, trace_sha256=digest(packed(traces)), scope="GIF 历史案例复算")


def score(task, key, terms):
    if task == key.lower():
        return 1000
    return max((len(t) for t in terms if re.search(r"(?<![a-z0-9])" + re.escape(t.lower()) +
                                                   r"(?![a-z0-9])", task)), default=0)


def recommend(db, manifest, args):
    task = args.task.strip().lower()
    check(task, "选型任务不能为空")
    for n in (args.memory_mb, args.frame_budget_ms):
        check(n is None or math.isfinite(n) and n > 0, "预算必须为正的有限数值")
    mobile = bool(re.search("移动端|手机|mobile", task))
    device = args.device or ("mobile" if mobile else "unknown")
    if device == "mobile" and re.search("软阴影|soft shadow", task):
        task += " mobile soft shadow"
    hits = {}
    for row in manifest["items"]:
        if row["kind"] != "decision":
            continue
        s, key = row["source"], row["record_id"]
        rule = record(db, key, s)["data"]
        terms = rule.get("intents", GIF_TERMS.get(key, ()))
        weight = score(task, key, terms)
        if weight > hits.get(s, (0,))[0]:
            hits[s] = weight, rule, row
    result = dict(task=args.task, device=device, api=args.api, quality=args.quality,
                  frame_budget_ms=args.frame_budget_ms, memory_mb=args.memory_mb,
                  estimated_ms=None, recommendation=None, candidates=[], rules=[],
                  note="按规则估算。未校准设备耗时，无法确认帧预算，需在目标场景实测。")
    if not hits:
        result["note"] = "未匹配规则，请提供更具体的渲染任务或决策 ID。"
        return result
    if "gif" in hits:
        _, rule, origin = hits["gif"]
        result["rules"].append(origin)
        result["engineering"] = {k: rule[k] for k in ("title", "hard_constraints", "conditions",
                                                     "required_measurements", "candidates", "fallbacks")}
        result["engineering"]["status"] = "待核对场景与设备能力，参考候选未计入自动排序"
    if "gkd" in hits:
        _, rule, origin = hits["gkd"]
        result["rules"].append(origin)
        target = QUALITY[args.quality]
        for c in rule["candidates"]:
            reasons = []
            if device not in c["device_any"]:
                reasons.append("设备不匹配")
            apis = {a.lower() for a in c["api_any"]}
            if args.api and "any" not in apis and args.api.lower() not in apis:
                reasons.append("API 不匹配")
            if args.memory_mb is not None and c["memory_mb"] > args.memory_mb:
                reasons.append("超出内存预算")
            if apis == {"cpu_offline"} and not re.search("离线|参考|offline|reference", task):
                reasons.append("仅适用于离线参考")
            result["candidates"].append(dict(c, excluded_reasons=reasons, eligible=not reasons))
        result["candidates"].sort(key=lambda c: (not c["eligible"], c["quality"] < target,
                                                 abs(c["quality"] - target), c["memory_mb"]))
        result["recommendation"] = next((c for c in result["candidates"] if c["eligible"]), None)
    return result
